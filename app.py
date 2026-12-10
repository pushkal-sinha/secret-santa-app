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

@st.dialog("🎉 You're on the nice list!")
def registration_success_dialog():
    st.markdown("""
    <div style="text-align:center;padding:8px 6px 14px">
      <div style="font-size:62px;line-height:1.25">🎁</div>
      <div style="font-family:'Baloo 2',cursive;font-size:25px;font-weight:800;color:#087f5b;margin:4px 0 8px">Registration complete!</div>
      <div style="font-size:15px;line-height:1.65;color:#40594d">
        Your name is on Santa's list. The organiser will email you
        your secret match once the draw is complete.
      </div>
      <div style="display:inline-block;margin-top:15px;padding:9px 15px;border-radius:22px;background:#fff2c4;color:#9b4b28;font-weight:900;font-size:12px">
        ✨ Keep it secret. Let the fun begin!
      </div>
    </div>
    """, unsafe_allow_html=True)
    if st.button("Wonderful! 🎄", use_container_width=True):
        st.rerun()


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Baloo+2:wght@500;600;700;800&family=Nunito:wght@400;600;700;800;900&display=swap');
:root{--red:#e83d4d;--deep:#a91f39;--green:#087f5b;--mint:#d8f5e7;--yellow:#ffd65a;--cream:#fff9e9;--ink:#263b35}
.stApp{background:radial-gradient(circle at 8% 12%,#ffe2a6 0 5%,transparent 5.5%),radial-gradient(circle at 93% 34%,#c8f0dc 0 6%,transparent 6.5%),linear-gradient(135deg,#fff7df,#ffe9e5 52%,#e6f8eb);color:var(--ink);font-family:'Nunito',sans-serif}
[data-testid="stHeader"]{background:transparent}.block-container{max-width:1120px;padding:1rem 1.4rem 3rem}
h1,h2,h3{font-family:'Baloo 2',cursive!important;color:#145b45!important;letter-spacing:-.02em}
p,label,.stMarkdown{color:var(--ink)}
.festive-ribbon{height:14px;border-radius:30px;margin:3px 0 17px;background:repeating-linear-gradient(135deg,#e83d4d 0 18px,#fff2c4 18px 36px,#07966a 36px 54px);box-shadow:0 4px 0 #e9c98a}
.hero{position:relative;overflow:hidden;border:4px solid white;border-radius:32px;padding:34px 38px;margin:0 0 18px;background:linear-gradient(115deg,#e83d4d 0%,#f45c57 53%,#ff9b55 100%);box-shadow:0 14px 0 rgba(174,44,53,.12),0 22px 45px rgba(110,56,39,.13);color:white}
.hero:before{content:"";position:absolute;inset:0;background-image:radial-gradient(#fff 1.8px,transparent 2px);background-size:27px 27px;opacity:.22}
.hero:after{content:"";position:absolute;width:230px;height:230px;border:28px solid rgba(255,231,143,.23);border-radius:50%;right:-80px;top:-110px}
.hero-grid{position:relative;z-index:1;display:grid;grid-template-columns:1.05fr .95fr;gap:10px;align-items:center;min-height:245px}
.hero-copy{max-width:560px}.hero-kicker{display:inline-block;background:#fff0b8;color:#a62b3d;padding:7px 13px;border-radius:30px;text-transform:uppercase;letter-spacing:.12em;font-size:10px;font-weight:900;margin-bottom:13px;box-shadow:0 3px 0 rgba(120,35,38,.12)}
.hero-title{color:#fff!important;font-family:'Baloo 2',cursive;font-size:clamp(43px,6vw,68px);line-height:.95;font-weight:800;margin:0 0 14px;text-shadow:0 4px 0 rgba(140,31,46,.18)}
.hero-sub{color:#fff9e9;font-size:15px;line-height:1.65;max-width:450px;margin:0;font-weight:700}
.hero-note{display:inline-flex;align-items:center;gap:8px;margin-top:20px;padding:10px 16px;border:2px dashed rgba(255,255,255,.8);border-radius:30px;color:#fff;background:rgba(139,26,49,.2);font-size:11px;font-weight:900;letter-spacing:.05em}
.hero-art{width:100%;max-width:410px;justify-self:end;filter:drop-shadow(0 12px 10px rgba(105,30,34,.2))}
.intro-strip{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin:0 0 24px}
.intro-item{display:flex;align-items:center;gap:12px;padding:15px 16px;background:#fff;border:2px solid #f3d9a5;border-radius:19px;box-shadow:0 5px 0 #f1dfc1}
.intro-item:nth-child(2){background:#e5f8ed;border-color:#b8e8ce;box-shadow:0 5px 0 #c7e8d3}.intro-item:nth-child(3){background:#fff0ef;border-color:#f5c8c7;box-shadow:0 5px 0 #f2d1cb}
.intro-icon{display:grid;place-items:center;width:43px;height:43px;flex:0 0 43px;border-radius:15px;background:#ffedb5;font-size:23px;transform:rotate(-5deg)}
.intro-item:nth-child(2) .intro-icon{background:#bcebd1;transform:rotate(5deg)}.intro-item:nth-child(3) .intro-icon{background:#ffd1cd}
.intro-label{color:#145b45;font-size:13px;font-weight:900}.intro-sub{color:#758078;font-size:10px;margin-top:2px;font-weight:700}
div[data-testid="stTabs"]{background:rgba(255,255,255,.7);padding:7px;border:2px solid white;border-radius:18px;margin-bottom:14px}
div[data-testid="stTabs"] button{font-weight:900;color:#65746b;padding:12px 18px;border-radius:12px}
div[data-testid="stTabs"] button[aria-selected="true"]{color:#fff;background:#087f5b;border-radius:12px}
div[data-testid="stForm"]{background:#fff;border:2px solid #f0dcae;border-radius:24px;padding:24px 26px 18px;box-shadow:0 7px 0 #f0dfc2,0 14px 28px rgba(75,64,38,.06)}
/* Friendly, high-contrast form fields */
div[data-testid="stTextInput"],div[data-testid="stTextArea"]{margin-bottom:13px}
div[data-testid="stTextInput"] label,div[data-testid="stTextArea"] label{font-family:'Nunito',sans-serif!important;font-size:14px!important;font-weight:900!important;color:#245943!important;margin-bottom:7px}
div[data-testid="stTextInput"] input,div[data-testid="stTextArea"] textarea{
  width:100%;border:2px solid #d9e8dc!important;border-radius:15px!important;
  background:#fbfff9!important;color:#243b32!important;
  font-family:'Nunito',sans-serif!important;font-size:15px!important;font-weight:700!important;
  padding:13px 15px!important;box-shadow:0 3px 0 rgba(8,127,91,.06)!important;
  transition:border-color .18s ease,box-shadow .18s ease,background .18s ease
}
div[data-testid="stTextInput"] input{min-height:52px!important}
div[data-testid="stTextArea"] textarea{min-height:100px!important;line-height:1.55!important}
div[data-testid="stTextInput"] input::placeholder,div[data-testid="stTextArea"] textarea::placeholder{color:#91a39a!important;font-weight:600!important;opacity:1}
div[data-testid="stTextInput"] input:focus,div[data-testid="stTextArea"] textarea:focus{
  border-color:#07966a!important;background:#fff!important;
  box-shadow:0 0 0 4px rgba(7,150,106,.13),0 3px 0 rgba(8,127,91,.08)!important
}
div[data-testid="stTextInput"] [data-baseweb="input"],div[data-testid="stTextArea"] [data-baseweb="textarea"]{border:0!important;background:transparent!important}
div[data-testid="stTextInput"] [data-baseweb="input"]:focus-within,div[data-testid="stTextArea"] [data-baseweb="textarea"]:focus-within{box-shadow:none!important}
div[data-testid="stTextInput"] [data-baseweb="input"] div{background:transparent!important}
div[data-testid="stTextInput"] [data-baseweb="input"] input{background:transparent!important}
div[data-testid="stTextArea"] textarea{resize:vertical!important}
@media(max-width:720px){
  div[data-testid="stTextInput"] input{min-height:54px!important;font-size:16px!important}
  div[data-testid="stTextArea"] textarea{font-size:16px!important;min-height:112px!important}
}
div.stButton>button,div[data-testid="stFormSubmitButton"] button{background:#087f5b;color:white;border:0;border-radius:14px;padding:.72rem 1.2rem;font-weight:900;min-height:48px;box-shadow:0 5px 0 #055e43;transition:all .15s}
div.stButton>button:hover,div[data-testid="stFormSubmitButton"] button:hover{background:#06694c;color:white;transform:translateY(-2px);box-shadow:0 7px 0 #055e43}
div.stButton>button:disabled{background:#cfcfc8;color:#777;box-shadow:none}
div[data-testid="stMetric"]{background:#fff;border:2px solid #f0dcae;border-radius:18px;padding:17px 19px;box-shadow:0 5px 0 #f0dfc2}
div[data-testid="stMetricLabel"]{color:#68776d;font-weight:800}div[data-testid="stMetricValue"]{color:#087f5b;font-family:'Baloo 2',cursive}
div[data-testid="stAlert"]{border-radius:14px}[data-testid="stDataFrame"]{border:2px solid #f0dcae;border-radius:14px;overflow:hidden}
hr{border-color:#efdcb5}.footer-note{text-align:center;color:#6e8175;font-size:12px;font-weight:800;padding:26px 0 0}
.section-intro{color:#758078;margin-top:-8px;margin-bottom:18px;font-weight:700}
@media(max-width:720px){.block-container{padding:.7rem .8rem 2rem}.hero{padding:24px 20px;border-radius:23px}.hero-grid{grid-template-columns:1fr;min-height:auto}.hero-art{max-width:245px;margin:0 auto -6px}.hero-title{font-size:48px}.intro-strip{grid-template-columns:1fr;gap:10px}.intro-item{padding:11px 13px}div[data-testid="stForm"]{padding:17px 14px 12px}div[data-testid="stTabs"] button{padding:9px 8px;font-size:12px}}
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
<div class="festive-ribbon"></div>
<div class="hero">
  <div class="hero-grid">
    <div class="hero-copy">
      <div class="hero-kicker">🎅 North Pole approved · Secret Santa season</div>
      <div class="hero-title">Ho ho ho!<br>Let’s get gifting!</div>
      <p class="hero-sub">Pick a name, spread some cheer, and make someone’s Christmas extra magical. Sign up and let the festive fun begin!</p>
      <div class="hero-note">✧ &nbsp; BIG SURPRISES · HAPPY HEARTS · SECRET SMILES</div>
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
  <div class="intro-item"><div class="intro-icon">🎄</div><div><div class="intro-label">Get on the nice list</div><div class="intro-sub">Tell us what makes you smile</div></div></div>
  <div class="intro-item"><div class="intro-icon">🎁</div><div><div class="intro-label">Meet your mystery match</div><div class="intro-sub">The organiser makes the magic</div></div></div>
  <div class="intro-item"><div class="intro-icon">✨</div><div><div class="intro-label">Make someone’s day</div><div class="intro-sub">Your secret arrives by email</div></div></div>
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
                    registration_success_dialog()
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
