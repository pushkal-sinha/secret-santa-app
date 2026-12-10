import logging
import random

import gspread
import requests
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="Secret Santa", page_icon="🎅", layout="wide")

# Streamlit Cloud exposes these messages under Manage app -> Logs.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("secret_santa")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700;800&display=swap');
:root { --cranberry:#a9283a; --cranberry-dark:#7f1d2d; --pine:#173f35; --cream:#fbf7f0; --ink:#27342f; --muted:#748078; }
.stApp { background: radial-gradient(ellipse at 12% 0%, #f6e6df 0%, transparent 38%), linear-gradient(180deg,#fbf7f0 0%,#f7f3eb 100%); color:var(--ink); font-family:'DM Sans',sans-serif; }
[data-testid="stHeader"] { background:transparent; }
.block-container { max-width:1120px; padding:2.2rem 2.2rem 3.5rem; }
h1,h2,h3 { color:var(--pine); font-family:'Playfair Display',serif; letter-spacing:-.02em; }
p, label, .stMarkdown { color:var(--ink); }
.hero { position:relative; overflow:hidden; background:linear-gradient(115deg,#173f35 0%,#245748 58%,#a9283a 150%); border-radius:26px; padding:38px 42px; margin:0 0 28px; color:#fff; box-shadow:0 18px 44px rgba(23,63,53,.14); }
.hero:after { content:'✳'; position:absolute; right:42px; top:-34px; font-size:190px; color:rgba(255,255,255,.08); transform:rotate(14deg); }
.hero-kicker { color:#f4c9bd; text-transform:uppercase; letter-spacing:.19em; font-size:11px; font-weight:700; margin-bottom:12px; }
.hero-title { color:#fff; font-family:'Playfair Display',serif; font-size:clamp(34px,5vw,54px); line-height:1.05; font-weight:700; margin:0 0 10px; }
.hero-sub { color:#e8eee8; font-size:15px; max-width:540px; margin:0; }
div[data-testid="stTabs"] button { font-weight:700; color:#65746b; padding:14px 18px; }
div[data-testid="stTabs"] button[aria-selected="true"] { color:var(--cranberry); border-bottom-color:var(--cranberry); }
div[data-testid="stForm"] { background:rgba(255,255,255,.88); border:1px solid #e9e1d6; border-radius:20px; padding:24px 26px 18px; box-shadow:0 8px 28px rgba(56,45,32,.045); }
.stTextInput input,.stTextArea textarea { border-radius:11px; border:1px solid #dedbd2; background:#fffdfa; }
.stTextInput input:focus,.stTextArea textarea:focus { border-color:#a9283a; box-shadow:0 0 0 1px #a9283a; }
.stTextInput label,.stTextArea label { font-weight:600; color:#35483e; }
div.stButton>button,div[data-testid="stFormSubmitButton"] button { background:var(--cranberry); color:white; border:0; border-radius:11px; padding:.68rem 1.15rem; font-weight:700; min-height:46px; transition:all .18s ease; }
div.stButton>button:hover,div[data-testid="stFormSubmitButton"] button:hover { background:var(--cranberry-dark); color:white; transform:translateY(-1px); box-shadow:0 7px 16px rgba(169,40,58,.18); }
div.stButton>button:disabled { background:#d9d1c9; color:#777; }
div[data-testid="stMetric"] { background:white; border:1px solid #e9e1d6; border-radius:16px; padding:18px 20px; box-shadow:0 6px 18px rgba(56,45,32,.04); }
div[data-testid="stMetricLabel"] { color:#68776d; font-weight:600; }
div[data-testid="stMetricValue"] { color:var(--pine); font-family:'Playfair Display',serif; }
div[data-testid="stAlert"] { border-radius:12px; }
[data-testid="stDataFrame"] { border:1px solid #e9e1d6; border-radius:14px; overflow:hidden; }
hr { border-color:#e7dfd3; }
.footer-note { text-align:center; color:#7a847d; font-size:12px; padding:24px 0 0; }
.section-intro { color:#758078; margin-top:-8px; margin-bottom:18px; }
@media(max-width:700px) { .block-container{padding:1rem 1rem 2rem}.hero{padding:28px 24px;border-radius:19px}.hero:after{right:10px;font-size:130px}div[data-testid="stForm"]{padding:17px 15px 12px} }
</style>
""", unsafe_allow_html=True)

HEADERS = ["name", "email", "address", "interests", "wishlist", "avoid_gifts", "assigned_to", "drawn"]


def get_sheet():
    logger.info("Google Sheets connection: starting credential and spreadsheet checks")
    try:
        service_account = dict(st.secrets["gcp_service_account"])
        logger.info("Google Sheets credentials loaded from Streamlit secrets")
        credentials = Credentials.from_service_account_info(
            service_account,
            scopes=["https://www.googleapis.com/auth/spreadsheets"])
        client = gspread.authorize(credentials)
        spreadsheet_id = st.secrets["app"]["spreadsheet_id"].strip()
        sheet = client.open_by_key(spreadsheet_id).sheet1
        logger.info("Google Sheets connection successful; worksheet opened")
        if not sheet.get_all_values():
            sheet.append_row(HEADERS)
            logger.info("Initialized empty worksheet with expected headers")
        elif sheet.row_values(1) != HEADERS:
            logger.error("Google Sheet header mismatch")
            raise RuntimeError("Unexpected spreadsheet columns. Expected: " + ", ".join(HEADERS))
        return sheet
    except Exception:
        logger.exception("Google Sheets connection failed")
        raise


def send_assignment(email, giver, recipient):
    cfg = st.secrets["email"]
    api_key = cfg["resend_api_key"]
    sender = cfg["sender"]
    body_text = (
        f"Hello {giver},\n\nYour Secret Santa recipient is:\n"
        f"Name: {recipient['name']}\n"
        f"Delivery address: {recipient['address'] or 'Not provided'}\n"
        f"Interests: {recipient['interests'] or 'Not provided'}\n"
        f"Wishlist: {recipient['wishlist'] or 'Not provided'}\n"
        f"Things to avoid: {recipient['avoid_gifts'] or 'Not provided'}\n\n"
        "Please keep your assignment secret. Happy gifting!"
    )
    logger.info("Resend request starting (recipient address withheld from logs)")
    try:
        response = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"from": sender, "to": [email], "subject": "Your Secret Santa assignment", "text": body_text},
            timeout=30,
        )
    except requests.RequestException:
        logger.exception("Resend network/request failure")
        raise

    if not response.ok:
        # Log the HTTP status only; avoid logging credentials, recipient details, or message content.
        logger.error("Resend rejected email request with HTTP %s", response.status_code)
        raise RuntimeError(f"Resend API returned HTTP {response.status_code}. Check app logs and Resend dashboard.")
    logger.info("Resend accepted email request (HTTP %s)", response.status_code)


def get_people(sheet):
    people = sheet.get_all_records()
    logger.info("Loaded participant records from Google Sheets: count=%d", len(people))
    return people


st.markdown("""
<div class="hero">
  <div class="hero-kicker">The season of giving</div>
  <div class="hero-title">A little mystery.<br> A lot of magic.</div>
  <p class="hero-sub">Your Secret Santa exchange starts here. Add your details, share your wish list, and let the organiser take care of the surprise.</p>
</div>
""", unsafe_allow_html=True)

try:
    sheet = get_sheet()
except Exception:
    st.error("Could not connect to Google Sheets. Open Manage app → Logs for the detailed error.")
    st.info("Check that the Spreadsheet ID is correct, the service-account email has Editor access, and Streamlit Secrets contain the complete [gcp_service_account] section.")
    st.stop()

join_tab, admin_tab = st.tabs(["🎁  Join the exchange", "🔐  Organiser"])

with join_tab:
    st.subheader("Join the gift exchange")
    st.markdown('<p class="section-intro">Tell us a little about yourself so your Secret Santa can choose something thoughtful.</p>', unsafe_allow_html=True)
    with st.form("registration", clear_on_submit=True):
        identity_col, email_col = st.columns(2)
        with identity_col:
            name = st.text_input("Your name *", placeholder="e.g. Alex Morgan")
        with email_col:
            email = st.text_input("Email address *", placeholder="you@example.com")
        address = st.text_area("Delivery address", placeholder="Where should your gift be delivered?", height=90)
        interests_col, wishlist_col = st.columns(2)
        with interests_col:
            interests = st.text_area("A few things you love", placeholder="Books, coffee, running, music…", height=115)
        with wishlist_col:
            wishlist = st.text_area("Gift ideas / wishlist", placeholder="Anything you've been wanting?", height=115)
        avoid = st.text_area("Please don't gift me…", placeholder="Things you'd prefer to avoid (optional)", height=90)
        st.caption("Your details are shared only with the organiser and your assigned Secret Santa.")
        submit = st.form_submit_button("✨  Save my registration", use_container_width=True)
    if submit:
        if not name.strip() or "@" not in email or "." not in email.split("@")[-1]:
            st.error("Enter your name and a valid email address.")
        else:
            try:
                people = get_people(sheet)
                if any(str(p.get("email", "")).strip().lower() == email.strip().lower() for p in people):
                    st.error("This email address is already registered.")
                elif any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people):
                    st.error("Registration is closed because the draw has already happened.")
                else:
                    sheet.append_row([name.strip(), email.strip().lower(), address.strip(),
                                      interests.strip(), wishlist.strip(), avoid.strip(), "", ""])
                    logger.info("Participant registration saved successfully")
                    st.success("Registration saved. The organiser will notify everyone after the draw.")
            except Exception:
                logger.exception("Participant registration failed while accessing Google Sheets")
                st.error("Registration could not be saved. Please check the app logs.")

with admin_tab:
    st.subheader("Organiser dashboard")
    st.markdown('<p class="section-intro">Sign in to review registrations and run the one-time draw.</p>', unsafe_allow_html=True)
    password = st.text_input("Admin password", type="password", placeholder="Enter organiser password")
    expected = st.secrets.get("admin", {}).get("password", "")
    if password and expected and password == expected:
        try:
            people = get_people(sheet)
        except Exception:
            logger.exception("Admin participant-list load failed")
            st.error("Could not load participants. Check the app logs.")
            people = []
        st.metric("Registered participants", len(people))
        if people:
            st.dataframe([{k: p.get(k, "") for k in HEADERS[:6]} for p in people],
                         use_container_width=True, hide_index=True)
        drawn = any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people)
        if drawn:
            st.success("The draw is complete. A second draw is disabled.")
        elif people:
            st.warning("Review the participant list. The draw cannot be undone in this app.")
            confirm = st.checkbox("I have reviewed the list and confirm the draw.")
            if st.button("Generate assignments and email participants",
                         disabled=(len(people) < 2 or not confirm)):
                logger.info("Admin initiated draw; participant_count=%d", len(people))
                order = list(range(len(people)))
                receivers = order[:]
                for _ in range(10000):
                    random.shuffle(receivers)
                    if all(i != receivers[i] for i in order):
                        break
                else:
                    logger.error("Could not create a valid derangement")
                    st.error("Could not create a valid draw.")
                    st.stop()
                try:
                    # Persist the complete draw before sending email to prevent accidental redraws.
                    for giver_idx, receiver_idx in enumerate(receivers):
                        sheet.update_cell(giver_idx + 2, 7, people[receiver_idx]["name"])
                        sheet.update_cell(giver_idx + 2, 8, "yes")
                    logger.info("Draw assignments saved to Google Sheets")
                except Exception:
                    logger.exception("Failed while saving draw assignments to Google Sheets")
                    st.error("Could not save the draw to Google Sheets. Check app logs before retrying.")
                    st.stop()

                sent, failed = 0, []
                for giver_idx, receiver_idx in enumerate(receivers):
                    try:
                        send_assignment(people[giver_idx]["email"],
                                        people[giver_idx]["name"], people[receiver_idx])
                        sent += 1
                    except Exception:
                        # Do not log participant addresses or assignment contents.
                        logger.exception("Assignment email failed for participant index %d", giver_idx)
                        failed.append(people[giver_idx]["email"])
                logger.info("Email batch finished; sent=%d failed=%d", sent, len(failed))
                st.success(f"Draw saved. Emails accepted by Resend: {sent}/{len(people)}.")
                if failed:
                    st.error("Email delivery failed for: " + ", ".join(failed) +
                             ". Assignments remain saved; do not run the draw again.")
    elif password and not expected:
        st.error("Admin password is not configured in Streamlit secrets.")
    elif password:
        logger.warning("An incorrect organiser password was entered")
        st.error("Incorrect admin password.")

st.markdown('<div class="footer-note">Made for sharing a little joy · Only the organiser can run the draw · Each participant receives only their own assignment</div>', unsafe_allow_html=True)
