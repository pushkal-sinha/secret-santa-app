import base64, hashlib, hmac, html, json, logging, os, random, re, secrets, smtplib, ssl, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.message import EmailMessage
from email.utils import formataddr
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import gspread
from google.oauth2.service_account import Credentials

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("secret_santa_api")
BASE_HEADERS = ["name", "email", "address", "interests", "wishlist", "avoid_gifts", "assigned_to", "drawn"]
FEEDBACK_HEADERS = ["feedback_token", "feedback_invite_sent", "feedback_submitted_at", "gift_loved", "gift_rating", "thoughtfulness_rating", "wishlist_match", "delivery_rating", "feedback_comments"]
ASSIGNMENT_HEADERS = ["assignment_token", "assigned_to_email"]
ACCESS_HEADERS = ["access_code"]
FEEDBACK_CONTROL_HEADERS = ["feedback_enabled"]
HEADERS = BASE_HEADERS + FEEDBACK_HEADERS + ASSIGNMENT_HEADERS + ACCESS_HEADERS + FEEDBACK_CONTROL_HEADERS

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

def normalize_access_code(value):
    code = str(value).strip()
    return code.zfill(4) if code.isdigit() and len(code) <= 4 else code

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
        sheet.update(range_name="I1:S1", values=[FEEDBACK_HEADERS + ASSIGNMENT_HEADERS])
    elif values[0] == BASE_HEADERS + FEEDBACK_HEADERS:
        sheet.update(range_name="R1:S1", values=[ASSIGNMENT_HEADERS])
    elif values[0] == BASE_HEADERS + FEEDBACK_HEADERS + ["assignment_token"]:
        sheet.update(range_name="S1", values=[["assigned_to_email"]])
    elif values[0] == BASE_HEADERS + FEEDBACK_HEADERS + ASSIGNMENT_HEADERS:
        sheet.update(range_name="T1", values=[ACCESS_HEADERS])
    elif values[0] not in [HEADERS, BASE_HEADERS + FEEDBACK_HEADERS + ASSIGNMENT_HEADERS + ACCESS_HEADERS]:
        raise RuntimeError("Google Sheet headers do not match the required columns")
    current_headers = sheet.row_values(1)
    if len(current_headers) < 20 or current_headers[19] != "access_code":
        sheet.update(range_name="T1", values=[ACCESS_HEADERS])
    current_headers = sheet.row_values(1)
    if len(current_headers) < 21 or current_headers[20] != "feedback_enabled":
        sheet.update(range_name="U1", values=[FEEDBACK_CONTROL_HEADERS])
    # Backfill codes for participants registered before this feature was added.
    existing = sheet.get_all_records()
    used_codes = {normalize_access_code(row.get("access_code", "")) for row in existing if str(row.get("access_code", "")).strip()}
    for row_number, person in enumerate(existing, start=2):
        if not str(person.get("access_code", "")).strip():
            if len(used_codes) >= 10000:
                raise RuntimeError("No unique four-digit registration codes remain")
            code = f"{secrets.randbelow(10000):04d}"
            while code in used_codes:
                code = f"{secrets.randbelow(10000):04d}"
            sheet.update(range_name=f"T{row_number}", values=[[code]])
            used_codes.add(code)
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

def email_shell(title, eyebrow, content, preheader):
    return f"""<!doctype html><html><body style="margin:0;padding:0;background:#f1f4ee;font-family:Arial,Helvetica,sans-serif;color:#203f32">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0">{preheader}</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f4ee;padding:32px 12px"><tr><td align="center">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fffdf7;border-radius:18px;overflow:hidden;border:1px solid #e6e9df">
    <tr><td style="background:#123d2e;padding:30px 32px 26px;text-align:center">
    <div style="font-size:12px;letter-spacing:4px;color:#f5d58d;font-weight:bold">✦ &nbsp; SECRET SANTA &nbsp; ✦</div>
    <div style="margin-top:12px;font-size:11px;letter-spacing:3px;color:#d5e6d9;font-weight:bold">SEU D2C</div>
    <div style="margin:20px auto 0;width:54px;height:3px;background:#d8ad61;border-radius:3px"></div>
    <h1 style="margin:18px 0 0;color:#fff8e9;font-size:28px;line-height:1.2">{title}</h1>
    <p style="margin:9px 0 0;color:#f2d99f;font-size:10px;letter-spacing:2px;font-weight:bold">{eyebrow}</p>
    </td></tr><tr><td style="padding:30px 32px 34px">{content}</td></tr>
    <tr><td style="background:#f8f2e6;padding:20px 28px;text-align:center;border-top:1px solid #eee4d2">
    <div style="font-size:12px;color:#315744;font-weight:bold">KEEP IT SECRET. KEEP IT THOUGHTFUL. KEEP IT MERRY.</div>
    <div style="margin-top:7px;font-size:10px;color:#8a978a">A little Christmas magic from SEU D2C</div>
    </td></tr></table></td></tr></table></body></html>"""

def email_escape(value):
    return html.escape(str(value or "Not provided"), quote=True)

def email_row(label, value):
    return f'<tr><td style="padding:11px 12px;border-bottom:1px solid #edf0e8;color:#728174;font-size:12px;width:34%;vertical-align:top">{label}</td><td style="padding:11px 12px;border-bottom:1px solid #edf0e8;color:#234b38;font-size:13px;line-height:1.55;font-weight:bold;white-space:pre-line">{email_escape(value)}</td></tr>'

def send_email(to_address, subject, plain, html_body):
    gmail_address = env("gmail_email", "GMAIL_EMAIL")
    app_password = env("gmail_app_password", "GMAIL_APP_PASSWORD").replace(" ", "")
    message = EmailMessage()
    message["From"] = formataddr(("Secret Santa | SEU D2C", gmail_address))
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(plain)
    message.add_alternative(html_body, subtype="html")
    context = ssl.create_default_context()
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=25) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(gmail_address, app_password)
        server.send_message(message)

def send_assignment(person, recipient):
    name = email_escape(person["name"])
    content = f"""<p style="margin:0 0 8px;color:#607466;font-size:14px">Hello <strong style="color:#214d3a">{name}</strong>,</p>
    <p style="margin:0 0 22px;color:#607466;font-size:14px;line-height:1.7">The moment is here. You've been matched with someone special for this year's gift exchange.</p>
    <div style="background:#fff2df;border:1px solid #f0d7a9;border-radius:12px;padding:18px 20px;text-align:center;margin-bottom:20px">
    <div style="font-size:10px;letter-spacing:2px;color:#a47b42;font-weight:bold">YOUR SECRET SANTA MATCH</div>
    <div style="font-size:25px;line-height:1.3;color:#b84143;font-weight:bold;margin-top:8px">{email_escape(recipient['name'])}</div></div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #e8ece3;border-radius:10px;overflow:hidden">{email_row("DELIVERY ADDRESS",recipient["address"])}{email_row("INTERESTS",recipient["interests"])}{email_row("WISHLIST",recipient["wishlist"])}{email_row("PLEASE AVOID",recipient["avoid_gifts"])}</table>
    <p style="margin:22px 0 0;padding:14px 16px;background:#edf5ed;border-radius:9px;color:#37634a;font-size:12px;line-height:1.6">🎁 <strong>Keep the surprise alive.</strong> Your match is just for you. Don't reveal it before the big exchange!</p>"""
    plain = f"Hello {person['name']},\n\nYour Secret Santa recipient is {recipient['name']}.\nDelivery address: {recipient['address'] or 'Not provided'}\nInterests: {recipient['interests'] or 'Not provided'}\nWishlist: {recipient['wishlist'] or 'Not provided'}\nThings to avoid: {recipient['avoid_gifts'] or 'Not provided'}\n\nPlease keep your assignment secret. Happy gifting!"
    send_email(person["email"], "🎁 Your SEU D2C Secret Santa match is here!", plain,
        email_shell("Your Secret Santa match is here!", "A LITTLE CHRISTMAS SURPRISE", content, "Your private Secret Santa assignment from SEU D2C."))

def send_feedback_invite(person):
    base_url = os.environ.get("APP_URL", "https://secret-santa-app-self-51f3.vercel.app").strip().rstrip("/")
    link = base_url + "/?feedback=" + person["feedback_token"]
    name = email_escape(person["name"])
    content = f"""<p style="margin:0 0 8px;color:#607466;font-size:14px">Hello <strong style="color:#214d3a">{name}</strong>,</p>
    <p style="margin:0 0 20px;color:#607466;font-size:14px;line-height:1.7">The gifts have been exchanged and the festive magic has happened. Now we'd love to hear how your surprise went.</p>
    <div style="background:#fff2df;border:1px solid #f0d7a9;border-radius:12px;padding:19px;text-align:center;margin-bottom:20px">
    <div style="font-size:35px">🎄 🎁 ✨</div><div style="margin-top:10px;color:#214d3a;font-size:17px;font-weight:bold">Did your gift make you smile?</div>
    <p style="margin:8px 0 0;color:#718174;font-size:12px;line-height:1.6">Rate your gift, thoughtfulness, wishlist match and delivery. It only takes a minute.</p></div>
    <div style="text-align:center;margin:26px 0"><a href="{html.escape(link, quote=True)}" style="display:inline-block;background:#c84949;color:#fff8ec;text-decoration:none;padding:15px 25px;border-radius:8px;font-size:13px;font-weight:bold">RATE MY GIFT &nbsp; ♥</a></div>
    <p style="margin:0;padding:13px 15px;background:#edf5ed;border-radius:9px;color:#37634a;font-size:11px;line-height:1.6">Your response is private and recorded for the organiser. This personal link can be used once.</p>"""
    plain = f"Hello {person['name']},\n\nThe gift exchange is complete! We'd love to hear how your gift went.\nShare a quick, private rating here: {link}\n\nYour feedback is recorded for the organiser. Thank you for being part of the exchange!"
    send_email(person["email"], "💝 SEU D2C: How did your Secret Santa gift go?", plain,
        email_shell("Did your gift make you smile?", "THE GIFT REVIEW", content, "Share your Secret Santa gift feedback with SEU D2C."))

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
        if path == "/api/feedback-status":
            try:
                people = get_sheet().get_all_records()
                enabled = bool(people and str(people[0].get("feedback_enabled", "")).strip().lower() in ["yes", "true", "1"])
                return respond(self, 200, {"enabled": enabled})
            except Exception:
                logger.exception("Could not load feedback availability")
                return respond(self, 200, {"enabled": False})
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
                safe = [{key: p.get(key, "") for key in HEADERS[:6]} | {"access_code": normalize_access_code(p.get("access_code", ""))} for p in people]
                drawn = any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people)
                invites_sent = sum(1 for p in people if str(p.get("feedback_invite_sent", "")).lower() == "yes")
                feedback_count = sum(1 for p in people if p.get("feedback_submitted_at"))
                feedback_enabled = bool(people and str(people[0].get("feedback_enabled", "")).strip().lower() in ["yes", "true", "1"])
                return respond(self, 200, {"participants": safe, "drawn": drawn, "feedback_enabled": feedback_enabled,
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

        if path == "/api/assignment-lookup":
            email = str(data.get("email", "")).strip().lower()
            access_code = str(data.get("access_code", "")).strip()
            if not re.fullmatch(r"\d{4}", access_code):
                return respond(self, 400, {"error": "Enter your 4-digit registration code."})
            if len(email) > 254 or not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", email):
                return respond(self, 400, {"error": "Enter the same email address you used to register."})
            try:
                people = get_sheet().get_all_records()
                person = next((p for p in people if hmac.compare_digest(str(p.get("email", "")).strip().lower(), email)), None)
                if not person or not hmac.compare_digest(normalize_access_code(person.get("access_code", "")), normalize_access_code(access_code)):
                    return respond(self, 404, {"error": "Email and registration code did not match. Check both details or contact the organiser if you have lost your code."})
                if str(person.get("drawn", "")).strip().lower() != "yes":
                    return respond(self, 409, {"error": "The draw hasn't happened yet. Please check back after the organiser completes it."})
                feedback_enabled = bool(people and str(people[0].get("feedback_enabled", "")).strip().lower() in ["yes", "true", "1"])
                recipient_email = str(person.get("assigned_to_email", "")).strip().lower()
                recipient = next((p for p in people if recipient_email and hmac.compare_digest(str(p.get("email", "")).strip().lower(), recipient_email)), None)
                if not recipient:
                    recipient_name = str(person.get("assigned_to", "")).strip()
                    matches = [p for p in people if str(p.get("name", "")).strip() == recipient_name]
                    recipient = matches[0] if len(matches) == 1 else None
                if not recipient:
                    return respond(self, 404, {"error": "Your match could not be loaded. Please contact the organiser."})
                logger.info("Participant assignment lookup completed")
                return respond(self, 200, {
                    "name": person.get("name", "there"),
                    "feedback_submitted": bool(person.get("feedback_submitted_at")),
                    "feedback_enabled": feedback_enabled,
                    "recipient": {key: recipient.get(key, "") for key in ["name", "address", "interests", "wishlist", "avoid_gifts"]}
                })
            except Exception:
                logger.exception("Participant assignment lookup failed")
                return respond(self, 500, {"error": "Could not load your match. Please try again."})

        if path == "/api/feedback":
            try:
                email = str(data.get("email", "")).strip().lower()
                access_code = normalize_access_code(data.get("access_code", ""))
                if not re.fullmatch(r"\d{4}", access_code):
                    return respond(self, 400, {"error": "Enter your 4-digit registration code."})
                if len(email) > 254 or not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", email):
                    return respond(self, 400, {"error": "Enter the registered email address used to find your match."})
                sheet = get_sheet()
                people = sheet.get_all_records()
                match = next(((row, p) for row, p in enumerate(people, start=2)
                    if hmac.compare_digest(str(p.get("email", "")).strip().lower(), email)), None)
                if not match or not hmac.compare_digest(normalize_access_code(match[1].get("access_code", "")), access_code):
                    return respond(self, 404, {"error": "Email and registration code did not match. Verify both details in the match tab."})
                if not people or str(people[0].get("feedback_enabled", "")).strip().lower() not in ["yes", "true", "1"]:
                    return respond(self, 403, {"error": "Feedback is currently closed. Please check back when the organiser enables it."})
                row_number, person = match
                if str(person.get("drawn", "")).strip().lower() != "yes":
                    return respond(self, 409, {"error": "Feedback is available after the organiser completes the draw."})
                if person.get("feedback_submitted_at"):
                    return respond(self, 409, {"error": "Feedback has already been recorded for this registration."})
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
                # K:Q on the participant's existing row stores timestamp, sentiment, four ratings, and comments.
                sheet.update(range_name=f"K{row_number}:Q{row_number}", values=[[submitted_at, loved, *ratings, comments]])
                logger.info("Participant feedback recorded in sheet row %d", row_number)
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
                used_codes = {normalize_access_code(person.get("access_code", "")) for person in people if str(person.get("access_code", "")).strip()}
                if len(used_codes) >= 10000:
                    return respond(self, 409, {"error": "No registration codes are available. Please contact the organiser."})
                access_code = f"{secrets.randbelow(10000):04d}"
                while access_code in used_codes:
                    access_code = f"{secrets.randbelow(10000):04d}"
                sheet.append_row([name, email, fields["address"], fields["interests"], fields["wishlist"], fields["avoid_gifts"], "", "", "", "", "", "", "", "", "", "", "", "", "", access_code], value_input_option="RAW")
                logger.info("New participant registered")
                return respond(self, 201, {"ok": True, "access_code": access_code})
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

        if path == "/api/admin/feedback-settings":
            if not is_admin(self):
                return respond(self, 401, {"error": "Please sign in again."})
            try:
                sheet = get_sheet()
                people = sheet.get_all_records()
                if not people or not any(str(person.get("drawn", "")).strip().lower() == "yes" for person in people):
                    return respond(self, 409, {"error": "Complete the draw before enabling feedback."})
                enabled = data.get("enabled") is True
                sheet.update(range_name="U2", values=[["yes" if enabled else "no"]])
                return respond(self, 200, {"ok": True, "enabled": enabled})
            except Exception:
                logger.exception("Could not update feedback availability")
                return respond(self, 500, {"error": "Could not update feedback availability."})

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

        if path == "/api/admin/reset-draw":
            if not is_admin(self):
                return respond(self, 401, {"error": "Please sign in again."})
            try:
                sheet = get_sheet()
                people = sheet.get_all_records()
                if not people or not any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people):
                    return respond(self, 409, {"error": "There is no completed draw to reset."})
                # Keep registrations (A:F), but clear assignments, draw flags,
                # feedback invitations/responses, and assignment lookup data (G:S).
                sheet.batch_clear([f"G2:S{len(people) + 1}"])
                sheet.update(range_name="U2", values=[["no"]])
                logger.warning("Draw reset by organiser; participant_count=%d", len(people))
                return respond(self, 200, {
                    "ok": True,
                    "participants_preserved": len(people),
                    "message": "The previous draw and its feedback data were cleared. Participants are still registered, and new registrations are open."
                })
            except Exception:
                logger.exception("Draw reset failed")
                return respond(self, 500, {"error": "The draw could not be reset. Check the organiser logs before trying again."})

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
                # Save every assignment before participants can look up their matches.
                updates = []
                assignment_emails = []
                for i in indices:
                    people[i]["feedback_token"] = secrets.token_urlsafe(32)
                    recipient = people[receivers[i]]
                    updates.append([recipient["name"], "yes", people[i]["feedback_token"], ""])
                    assignment_emails.append([recipient["email"]])
                sheet.update(range_name=f"G2:J{len(people) + 1}", values=updates)
                sheet.update(range_name=f"S2:S{len(people) + 1}", values=assignment_emails)
                logger.info("Draw saved before email delivery; participant_count=%d", len(people))
                logger.info("Draw saved; email delivery skipped; participant_count=%d", len(people))
                return respond(self, 200, {"ok": True, "total": len(people), "sent": 0, "failed": [],
                    "message": "The draw is saved. Participants can enter their registered email on the site to view their match."})
            except Exception:
                logger.exception("Draw operation failed")
                return respond(self, 500, {"error": "The draw could not be completed. Check Vercel function logs before retrying."})
        return respond(self, 404, {"error": "Not found."})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.end_headers()
