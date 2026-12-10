import base64, hashlib, hmac, json, logging, os, random, re, secrets, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import gspread, requests
from google.oauth2.service_account import Credentials

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("secret_santa_api")
BASE_HEADERS = ["name", "email", "address", "interests", "wishlist", "avoid_gifts", "assigned_to", "drawn"]
FEEDBACK_HEADERS = ["feedback_token", "feedback_invite_sent", "feedback_submitted_at", "gift_loved", "gift_rating", "thoughtfulness_rating", "wishlist_match", "delivery_rating", "feedback_comments"]
HEADERS = BASE_HEADERS + FEEDBACK_HEADERS

def env(name, *fallback_names):
    for key in (name, *fallback_names):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    raise RuntimeError("Missing server environment variable: " + name)

def service_account_info():
    raw_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw_json:
        account = json.loads(raw_json)
        account["token_uri"] = "https://oauth2.googleapis.com/token"
        return account
    # These are the core service-account fields. Certificate URL metadata is
    # optional and is not needed to authenticate to Google Sheets.
    required_fields = ["type", "project_id", "private_key_id", "private_key",
                       "client_email", "client_id"]
    optional_fields = ["auth_uri", "auth_provider_x509_cert_url", "client_x509_cert_url"]
    account = {key: os.environ[key] for key in required_fields + optional_fields if os.environ.get(key)}
    missing = [key for key in required_fields if key not in account]
    if missing:
        raise RuntimeError("Missing Google service account fields: " + ", ".join(missing))
    # Vercel environment variables may contain the JSON-escaped PEM string.
    # Convert literal newline escapes and remove accidental wrapping characters.
    private_key = account["private_key"].strip().strip('"').strip("'")
    private_key = private_key.replace("\\n", "\n").replace("\\r", "")
    if private_key.startswith("\\") and private_key.lstrip("\\").startswith("-----BEGIN"):
        private_key = private_key.lstrip("\\")
    account["private_key"] = private_key.strip()
    # Service-account JWTs must be exchanged at Google's OAuth token endpoint.
    # Avoid a miscopied auth_uri (accounts.google.com) being used as token_uri.
    account["token_uri"] = "https://oauth2.googleapis.com/token"
    return account

def get_sheet():
    account = service_account_info()
    credentials = Credentials.from_service_account_info(account, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    try:
        sheet = gspread.authorize(credentials).open_by_key(env("spreadsheet_id", "GOOGLE_SHEET_ID")).sheet1
    except Exception as exc:
        # Log the Google response without ever logging credentials or key material.
        frames = traceback.extract_tb(exc.__traceback__)
        last_frame = frames[-1] if frames else None
        location = f"{last_frame.filename.rsplit('/', 1)[-1]}:{last_frame.lineno} in {last_frame.name}" if last_frame else "unknown"
        frame = exc.__traceback__
        while frame and frame.tb_next:
            frame = frame.tb_next
        local_data = frame.tb_frame.f_locals if frame else {}
        response_data = local_data.get("response_data")
        response = local_data.get("response")
        token_uri = account.get("token_uri", "")
        from urllib.parse import urlparse
        token_host = urlparse(token_uri).hostname or "invalid"
        logger.error(
            "Google Sheets connection failed (%s) at %s: %s; token_host=%s; response_data_type=%s; response_data_length=%s; response_status=%s",
            type(exc).__name__, location, str(exc)[:300], token_host,
            type(response_data).__name__ if response_data is not None else "missing",
            len(response_data) if isinstance(response_data, (str, bytes, dict, list)) else "n/a",
            getattr(response, "status", getattr(response, "status_code", "unknown"))
        )
        raise
    values = sheet.get_all_values()
    if not values:
        sheet.append_row(HEADERS)
    elif values[0] == BASE_HEADERS:
        sheet.update(range_name="I1:Q1", values=[FEEDBACK_HEADERS])
    elif values[0] != HEADERS:
        raise RuntimeError("Google Sheet headers do not match the required columns")
    return sheet

def read_json(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    if length < 1 or length > 100000:
        raise ValueError("Invalid request body")
    return json.loads(handler.rfile.read(length).decode("utf-8"))

def token_for_admin():
    secret = env("admin_session_secret", "ADMIN_SESSION_SECRET", "password", "ADMIN_PASSWORD").encode()
    payload = json.dumps({"admin": True, "exp": int(time.time()) + 21600}, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    signature = hmac.new(secret, encoded.encode(), hashlib.sha256).digest()
    signed = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return encoded + "." + signed

def is_admin(handler):
    header = handler.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return False
    try:
        encoded, supplied = header[7:].split(".", 1)
        expected = base64.urlsafe_b64encode(hmac.new(env("admin_session_secret", "ADMIN_SESSION_SECRET", "password", "ADMIN_PASSWORD").encode(), encoded.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(expected, supplied):
            return False
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        return payload.get("admin") is True and int(payload.get("exp", 0)) > int(time.time())
    except Exception:
        return False

def send_assignment(person, recipient):
    message = (
        f"Hello {person['name']},\n\nYour Secret Santa recipient is:\n"
        f"Name: {recipient['name']}\nDelivery address: {recipient['address'] or 'Not provided'}\n"
        f"Interests: {recipient['interests'] or 'Not provided'}\nWishlist: {recipient['wishlist'] or 'Not provided'}\n"
        f"Things to avoid: {recipient['avoid_gifts'] or 'Not provided'}\n\nPlease keep your assignment secret. Happy gifting!"
    )
    response = requests.post("https://api.resend.com/emails",
        headers={"Authorization": "Bearer " + env("resend_api_key", "RESEND_API_KEY"), "Content-Type": "application/json"},
        json={"from": env("sender", "RESEND_FROM"), "to": [person["email"]], "subject": "Your Secret Santa assignment", "text": message},
        timeout=20)
    if not response.ok:
        raise RuntimeError("Resend returned HTTP " + str(response.status_code))

def send_feedback_invite(person):
    base_url = os.environ.get("APP_URL", "https://secret-santa-app-self-51f3.vercel.app").strip().rstrip("/")
    link = base_url + "/?feedback=" + person["feedback_token"]
    message = (
        f"Hello {person['name']},\\n\\nThe gift exchange is complete! We'd love to hear how your gift went.\\n"
        f"Share a quick, private rating here: {link}\\n\\n"
        "Your feedback is recorded for the organiser and won't reveal anyone else's responses.\\n"
        "Thank you for being part of the exchange!"
    )
    response = requests.post("https://api.resend.com/emails",
        headers={"Authorization": "Bearer " + env("resend_api_key", "RESEND_API_KEY"), "Content-Type": "application/json"},
        json={"from": env("sender", "RESEND_FROM"), "to": [person["email"]], "subject": "How did your Secret Santa gift go?", "text": message},
        timeout=20)
    if not response.ok:
        raise RuntimeError("Resend returned HTTP " + str(response.status_code))

def respond(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store, max-age=0")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(body)

class handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        logger.info("HTTP %s %s", self.command, self.path.split("?")[0])

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parse_qs(parsed.query).get("route", [""])[0]
        path = "/api/" + route if route else parsed.path
        if path == "/api/health":
            return respond(self, 200, {"ok": True})
        if path == "/api/feedback":
            token = parse_qs(parsed.query).get("token", [""])[0]
            if not token:
                return respond(self, 400, {"error": "This feedback link is incomplete."})
            try:
                people = get_sheet().get_all_records()
                person = next((p for p in people if p.get("feedback_token") and hmac.compare_digest(str(p.get("feedback_token")), token)), None)
                if not person or str(person.get("feedback_invite_sent", "")).lower() != "yes":
                    return respond(self, 404, {"error": "This feedback link isn't valid yet. Please use the link from your invitation email."})
                return respond(self, 200, {"name": person.get("name", "there"), "submitted": bool(person.get("feedback_submitted_at"))})
            except Exception:
                logger.exception("Could not validate feedback link")
                return respond(self, 500, {"error": "Could not load the feedback form."})
        if path == "/api/admin/participants":
            if not is_admin(self):
                return respond(self, 401, {"error": "Please sign in again."})
            try:
                people = get_sheet().get_all_records()
                safe = [{key: p.get(key, "") for key in HEADERS[:6]} for p in people]
                drawn = any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people)
                invites_sent = sum(1 for p in people if str(p.get("feedback_invite_sent", "")).lower() == "yes")
                feedback_count = sum(1 for p in people if p.get("feedback_submitted_at"))
                return respond(self, 200, {"participants": safe, "drawn": drawn,
                    "feedback_invites_sent": invites_sent, "feedback_submitted": feedback_count, "feedback_total": len(people)})
            except Exception:
                logger.exception("Could not load participant list")
                return respond(self, 500, {"error": "Could not load the participant list."})
        return respond(self, 404, {"error": "Not found."})

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parse_qs(parsed.query).get("route", [""])[0]
        path = "/api/" + route if route else parsed.path
        try:
            data = read_json(self)
        except Exception:
            return respond(self, 400, {"error": "Please provide valid form data."})

        if path == "/api/feedback":
            try:
                token = str(data.get("token", "")).strip()
                if not token:
                    return respond(self, 400, {"error": "This feedback link is incomplete."})
                sheet = get_sheet()
                people = sheet.get_all_records()
                match = next(((row, p) for row, p in enumerate(people, start=2)
                    if p.get("feedback_token") and hmac.compare_digest(str(p.get("feedback_token")), token)), None)
                if not match or str(match[1].get("feedback_invite_sent", "")).lower() != "yes":
                    return respond(self, 404, {"error": "This feedback link isn't valid yet."})
                row_number, person = match
                if person.get("feedback_submitted_at"):
                    return respond(self, 409, {"error": "Your feedback has already been recorded. Thank you!"})
                loved = str(data.get("gift_loved", "")).strip()
                if loved not in ["Loved it", "It was okay", "Not for me"]:
                    return respond(self, 400, {"error": "Please choose how you felt about your gift."})
                try:
                    ratings = [int(data.get(key, 0)) for key in ["gift_rating", "thoughtfulness_rating", "wishlist_match", "delivery_rating"]]
                    if any(value < 1 or value > 5 for value in ratings):
                        raise ValueError()
                except (ValueError, TypeError):
                    return respond(self, 400, {"error": "Please complete all four ratings from 1 to 5."})
                comments = str(data.get("feedback_comments", "")).strip()[:1000]
                submitted_at = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
                sheet.update(range_name=f"K{row_number}:Q{row_number}", values=[[submitted_at, loved, *ratings, comments]])
                return respond(self, 200, {"ok": True, "message": "Your feedback has been saved. Thank you!"})
            except Exception:
                logger.exception("Feedback submission failed")
                return respond(self, 500, {"error": "Your feedback couldn't be saved. Please try again."})

        if path == "/api/register":
            try:
                name = str(data.get("name", "")).strip()
                email = str(data.get("email", "")).strip().lower()
                # Email is the unique participant key. Reject lists and malformed addresses.
                if not name or len(name) > 100 or len(email) > 254 or not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", email):
                    return respond(self, 400, {"error": "Enter one valid email address only. Multiple email addresses aren't allowed."})
                fields = {key: str(data.get(key, "")).strip()[:1000] for key in ["address", "interests", "wishlist", "avoid_gifts"]}
                sheet = get_sheet()
                people = sheet.get_all_records()
                registered_emails = {
                    str(person.get("email", "")).strip().lower()
                    for person in people
                    if str(person.get("email", "")).strip()
                }
                if email in registered_emails:
                    return respond(self, 409, {"error": "This email address is already registered. Each participant must use a unique email address."})
                if any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people):
                    return respond(self, 409, {"error": "Registration is closed because the draw has happened."})
                sheet.append_row([name, email, fields["address"], fields["interests"], fields["wishlist"], fields["avoid_gifts"], "", ""], value_input_option="RAW")
                logger.info("New participant registered")
                return respond(self, 201, {"ok": True})
            except Exception:
                logger.exception("Registration failed")
                return respond(self, 500, {"error": "Registration could not be saved. Please try again."})

        if path == "/api/admin/login":
            try:
                supplied = str(data.get("password", ""))
                if not hmac.compare_digest(supplied, env("password", "ADMIN_PASSWORD")):
                    return respond(self, 401, {"error": "That password isn't correct."})
                return respond(self, 200, {"token": token_for_admin()})
            except Exception:
                logger.exception("Admin login configuration error")
                return respond(self, 500, {"error": "Organiser login is not configured yet."})

        if path == "/api/admin/feedback-invite":
            if not is_admin(self):
                return respond(self, 401, {"error": "Please sign in again."})
            try:
                sheet = get_sheet()
                people = sheet.get_all_records()
                if not people or not any(str(p.get("drawn", "")).lower() == "yes" for p in people):
                    return respond(self, 409, {"error": "Complete the draw before sending feedback invitations."})
                # Also support draws completed before the feedback feature existed.
                for row_number, person in enumerate(people, start=2):
                    if str(person.get("drawn", "")).lower() == "yes" and not person.get("feedback_token"):
                        person["feedback_token"] = secrets.token_urlsafe(32)
                        sheet.update(range_name=f"I{row_number}", values=[[person["feedback_token"]]])
                people = sheet.get_all_records()
                pending = [(row, p) for row, p in enumerate(people, start=2) if p.get("feedback_token") and str(p.get("feedback_invite_sent", "")).lower() != "yes"]
                sent, failed = 0, []
                for row_number, person in pending:
                    try:
                        send_feedback_invite(person)
                        sheet.update(range_name=f"J{row_number}", values=[["yes"]])
                        sent += 1
                    except Exception:
                        logger.exception("Feedback invitation failed for participant row %d", row_number)
                        failed.append(person.get("name", "Participant"))
                return respond(self, 200, {"ok": True, "sent": sent, "failed": failed,
                    "message": "Feedback invitations sent. Failed invitations can be retried without resending successful ones."})
            except Exception:
                logger.exception("Feedback invitation process failed")
                return respond(self, 500, {"error": "Could not send feedback invitations. Check the Vercel logs."})

        if path == "/api/admin/draw":
            if not is_admin(self):
                return respond(self, 401, {"error": "Please sign in again."})
            try:
                sheet = get_sheet()
                people = sheet.get_all_records()
                if len(people) < 2:
                    return respond(self, 400, {"error": "At least two people must register before the draw."})
                if any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people):
                    return respond(self, 409, {"error": "The draw has already been completed. A second draw is disabled."})
                indices, receivers = list(range(len(people))), list(range(len(people)))
                for _ in range(10000):
                    random.shuffle(receivers)
                    if all(i != receiver for i, receiver in enumerate(receivers)):
                        break
                else:
                    return respond(self, 500, {"error": "Could not create a valid draw. Please try again."})
                # Save every assignment in one sheet update before attempting any email.
                updates = []
                for i in indices:
                    people[i]["feedback_token"] = secrets.token_urlsafe(32)
                    updates.append([people[receivers[i]]["name"], "yes", people[i]["feedback_token"], ""])
                sheet.update(range_name=f"G2:J{len(people) + 1}", values=updates)
                logger.info("Draw saved before email delivery; participant_count=%d", len(people))
                sent, failed = 0, []
                with ThreadPoolExecutor(max_workers=8) as pool:
                    futures = {pool.submit(send_assignment, people[i], people[receivers[i]]): i for i in indices}
                    for future in as_completed(futures):
                        index = futures[future]
                        try:
                            future.result()
                            sent += 1
                        except Exception:
                            logger.exception("Assignment email failed for participant index %d", index)
                            failed.append(people[index]["name"])
                return respond(self, 200, {"ok": True, "total": len(people), "sent": sent, "failed": failed,
                    "message": "The draw is saved. Do not run it again, even if some emails need attention."})
            except Exception:
                logger.exception("Draw operation failed")
                return respond(self, 500, {"error": "The draw could not be completed. Check Vercel function logs before retrying."})
        return respond(self, 404, {"error": "Not found."})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.end_headers()
