import logging
import random

import gspread
import requests
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="Secret Santa", page_icon="🎅", layout="centered")

# Streamlit Cloud exposes these messages under Manage app -> Logs.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("secret_santa")

st.markdown("""
<style>
.stApp {background:#fffafa;color:#421b1b}
h1,h2,h3 {color:#a51f2b}
div.stButton>button {background:#b51f2e;color:white;border:0;border-radius:9px}
div.stButton>button:hover {background:#8f1723;color:white}
[data-testid="stSidebar"] {background:#fff0f0}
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


st.title("Secret Santa")
st.caption("A little holiday magic, organised simply.")

try:
    sheet = get_sheet()
except Exception:
    st.error("Could not connect to Google Sheets. Open Manage app → Logs for the detailed error.")
    st.info("Check that the Spreadsheet ID is correct, the service-account email has Editor access, and Streamlit Secrets contain the complete [gcp_service_account] section.")
    st.stop()

join_tab, admin_tab = st.tabs(["Join the exchange", "Organiser"])

with join_tab:
    st.subheader("Participant registration")
    with st.form("registration", clear_on_submit=True):
        name = st.text_input("Full name *")
        email = st.text_input("Email address *")
        address = st.text_area("Delivery address")
        interests = st.text_area("Hobbies and interests")
        wishlist = st.text_area("Gift ideas / wishlist")
        avoid = st.text_area("What not to gift")
        submit = st.form_submit_button("Register")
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
    st.subheader("Organiser controls")
    password = st.text_input("Admin password", type="password")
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

st.caption("Only the organiser can run the draw. Each participant receives only their own assignment by email.")
