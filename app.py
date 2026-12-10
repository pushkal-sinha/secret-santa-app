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
:root { --cranberry:#a32638; --cranberry-dark:#7d1c2b; --pine:#123d32; --pine2:#205344; --gold:#d7ad63; --cream:#fbf7ef; --ink:#28372f; }
.stApp { background:radial-gradient(ellipse at 8% 0%,#f5e3dc 0%,transparent 34%),linear-gradient(180deg,#fcf8f1 0%,#f5f0e6 100%); color:var(--ink); font-family:'DM Sans',sans-serif; }
[data-testid="stHeader"] { background:transparent; }
.block-container { max-width:1120px; padding:1.6rem 2.1rem 3.2rem; }
h1,h2,h3 { color:var(--pine); font-family:'Playfair Display',serif; letter-spacing:-.025em; }
p,label,.stMarkdown { color:var(--ink); }
.christmas-top { height:9px; margin:0 0 22px; border-radius:0 0 12px 12px; background:repeating-linear-gradient(90deg,#a32638 0 28px,#e4bd75 28px 40px,#17483b 40px 68px); opacity:.9; }
.hero { position:relative; overflow:hidden; min-height:310px; border-radius:27px; padding:38px 42px; margin:0 0 24px; background:linear-gradient(112deg,#10392f 0%,#1d5141 58%,#7e2634 125%); box-shadow:0 20px 48px rgba(22,57,46,.18); color:white; }
.hero:before { content:""; position:absolute; inset:0; opacity:.18; background-image:radial-gradient(#fff 1px,transparent 1px); background-size:23px 23px; mask-image:linear-gradient(90deg,transparent 0%,black 100%); }
.hero-grid { position:relative; z-index:1; display:grid; grid-template-columns:1.05fr .95fr; gap:14px; align-items:center; min-height:230px; }
.hero-copy { max-width:560px; }
.hero-kicker { color:#f1c98e; text-transform:uppercase; letter-spacing:.2em; font-size:10px; font-weight:700; margin-bottom:14px; }
.hero-title { color:#fff; font-family:'Playfair Display',serif; font-size:clamp(36px,5vw,58px); line-height:1.02; font-weight:700; margin:0 0 13px; }
.hero-sub { color:#e7eee7; font-size:14px; line-height:1.7; max-width:465px; margin:0; }
.hero-note { display:inline-flex; align-items:center; gap:8px; margin-top:21px; padding:9px 13px; border:1px solid rgba(245,218,169,.38); border-radius:30px; color:#f8e5c3; font-size:11px; letter-spacing:.04em; background:rgba(255,255,255,.07); }
.hero-art { width:100%; max-width:410px; justify-self:end; filter:drop-shadow(0 15px 20px rgba(0,0,0,.17)); }
.intro-strip { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin:0 0 28px; }
.intro-item { display:flex; align-items:center; gap:12px; padding:14px 16px; background:rgba(255,255,255,.72); border:1px solid #e9dfd0; border-radius:15px; }
.intro-icon { display:grid; place-items:center; width:36px; height:36px; flex:0 0 36px; border-radius:12px; background:#f5e8df; font-size:18px; }
.intro-label { color:#244538; font-size:12px; font-weight:700; }
.intro-sub { color:#81877e; font-size:10px; margin-top:2px; }
div[data-testid="stTabs"] button { font-weight:700; color:#65746b; padding:13px 18px; }
div[data-testid="stTabs"] button[aria-selected="true"] { color:var(--cranberry); border-bottom-color:var(--cranberry); }
div[data-testid="stForm"] { background:rgba(255,255,255,.92); border:1px solid #e9e1d6; border-radius:21px; padding:25px 27px 18px; box-shadow:0 10px 30px rgba(56,45,32,.055); }
.stTextInput input,.stTextArea textarea { border-radius:11px; border:1px solid #dedbd2; background:#fffdfa; }
.stTextInput input:focus,.stTextArea textarea:focus { border-color:#a32638; box-shadow:0 0 0 1px #a32638; }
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
.footer-note { text-align:center; color:#7a847d; font-size:11px; padding:25px 0 0; }
.section-intro { color:#758078; margin-top:-8px; margin-bottom:18px; }
@media(max-width:720px) { .block-container{padding:1rem 1rem 2rem}.hero{padding:27px 23px;border-radius:20px}.hero-grid{grid-template-columns:1fr;min-height:auto}.hero-art{max-width:245px;margin:0 auto -10px}.hero-title{font-size:39px}.intro-strip{grid-template-columns:1fr;gap:8px}.intro-item{padding:10px 13px}div[data-testid="stForm"]{padding:17px 15px 12px} }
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
<div class="christmas-top"></div>
<div class="hero">
  <div class="hero-grid">
    <div class="hero-copy">
      <div class="hero-kicker">✦ The most wonderful time of the year ✦</div>
      <div class="hero-title">Give a little.<br>Feel a lot.</div>
      <p class="hero-sub">A little mystery, a thoughtful surprise, and the joy of giving. Sign up for this year's Secret Santa and let the festive magic begin.</p>
      <div class="hero-note">✧ &nbsp; GOOD GIFTS. GREAT MEMORIES. SECRET SMILES.</div>
    </div>
    <svg class="hero-art" viewBox="0 0 440 300" role="img" aria-label="Illustration of a decorated Christmas tree with wrapped presents">
      <defs>
        <linearGradient id="tree" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4d9870"/><stop offset="1" stop-color="#174b3b"/></linearGradient>
        <linearGradient id="giftRed" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e66c63"/><stop offset="1" stop-color="#a92d3c"/></linearGradient>
        <linearGradient id="giftGold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f2d28c"/><stop offset="1" stop-color="#c99b4d"/></linearGradient>
      </defs>
      <g fill="#fff2d6" opacity=".9"><circle cx="42" cy="40" r="2"/><circle cx="96" cy="78" r="1.7"/><circle cx="374" cy="45" r="2"/><circle cx="405" cy="110" r="1.6"/><circle cx="315" cy="22" r="1.5"/><circle cx="150" cy="25" r="1.4"/></g>
      <path d="M223 18l8 17 18 2-13 12 4 18-17-9-16 9 3-18-13-12 18-2z" fill="#f5d58e" stroke="#ffedc7" stroke-width="1.5"/>
      <path d="M223 62L159 145h38l-55 67h164l-55-67h38z" fill="url(#tree)" stroke="#82b88e" stroke-width="2"/>
      <path d="M223 62L159 145h38l-55 67h164l-55-67h38z" fill="none" stroke="#b6d2a7" stroke-opacity=".38" stroke-width="2"/>
      <rect x="209" y="211" width="28" height="34" rx="3" fill="#8e5738"/>
      <path d="M177 127q46 26 92 0M158 173q65 31 130 0" fill="none" stroke="#f0d28f" stroke-width="3" stroke-linecap="round" stroke-dasharray="2 7"/>
      <g stroke="#f8dfaa" stroke-width="1.4">
        <circle cx="191" cy="116" r="6" fill="#e7b45d"/><circle cx="246" cy="137" r="6" fill="#d75c59"/><circle cx="211" cy="164" r="6" fill="#e7b45d"/><circle cx="269" cy="184" r="6" fill="#d75c59"/><circle cx="177" cy="183" r="5" fill="#d75c59"/><circle cx="225" cy="92" r="5" fill="#e7b45d"/>
      </g>
      <g transform="translate(68 210)">
        <rect x="0" y="25" width="94" height="57" rx="6" fill="url(#giftRed)"/><rect x="39" y="25" width="15" height="57" fill="#f2cf88"/><rect x="0" y="44" width="94" height="10" fill="#f2cf88"/><path d="M46 26C9 8 22 -4 39 9c6 5 8 12 8 17m0 0C42 4 72 -7 67 9c-2 9-14 14-21 17" fill="none" stroke="#f4d79c" stroke-width="6" stroke-linecap="round"/>
      </g>
      <g transform="translate(278 220)">
        <rect x="0" y="20" width="92" height="53" rx="6" fill="url(#giftGold)"/><rect x="38" y="20" width="14" height="53" fill="#a52b3a"/><rect x="0" y="39" width="92" height="9" fill="#a52b3a"/><path d="M45 21C10 2 23 -8 39 5c5 4 7 10 7 16m0 0C43 2 72 -7 67 7c-2 8-14 12-21 14" fill="none" stroke="#b53a45" stroke-width="6" stroke-linecap="round"/>
      </g>
      <g fill="#f6d58f"><path d="M45 151l3 8 8 3-8 3-3 8-3-8-8-3 8-3z"/><path d="M383 167l2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/><path d="M327 72l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/></g>
    </svg>
  </div>
</div>
<div class="intro-strip">
  <div class="intro-item"><div class="intro-icon">🎄</div><div><div class="intro-label">Join the exchange</div><div class="intro-sub">Add your details and wish list</div></div></div>
  <div class="intro-item"><div class="intro-icon">🎁</div><div><div class="intro-label">Get your secret match</div><div class="intro-sub">The organiser handles the draw</div></div></div>
  <div class="intro-item"><div class="intro-icon">✨</div><div><div class="intro-label">Spread some cheer</div><div class="intro-sub">Your match arrives by email</div></div></div>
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
