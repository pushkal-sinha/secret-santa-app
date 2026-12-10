import random

import gspread
import requests
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="Secret Santa", page_icon="🎅", layout="centered")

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
    credentials = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]),
        scopes=["https://www.googleapis.com/auth/spreadsheets"])
    client = gspread.authorize(credentials)
    sheet = client.open(st.secrets["app"]["spreadsheet_name"]).sheet1
    if not sheet.get_all_values():
        sheet.append_row(HEADERS)
    elif sheet.row_values(1) != HEADERS:
        raise RuntimeError("Unexpected spreadsheet columns. Expected: " + ", ".join(HEADERS))
    return sheet


def send_assignment(email, giver, recipient):
    cfg = st.secrets["email"]
    api_key = cfg["resend_api_key"]
    sender = cfg["sender"]
    text = (
        f"Hello {giver},\n\nYour Secret Santa recipient is:\n"
        f"Name: {recipient['name']}\n"
        f"Delivery address: {recipient['address'] or 'Not provided'}\n"
        f"Interests: {recipient['interests'] or 'Not provided'}\n"
        f"Wishlist: {recipient['wishlist'] or 'Not provided'}\n"
        f"Things to avoid: {recipient['avoid_gifts'] or 'Not provided'}\n\n"
        "Please keep your assignment secret. Happy gifting!"
    )
    response = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": sender, "to": [email], "subject": "Your Secret Santa assignment", "text": text},
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Resend API error ({response.status_code}): {response.text[:500]}")


def get_people(sheet):
    return sheet.get_all_records()


st.title("Secret Santa")
st.caption("A little holiday magic, organised simply.")

try:
    sheet = get_sheet()
except Exception as exc:
    st.error("The app is not configured. Please check the Streamlit secrets and Google Sheet access.")
    st.caption(str(exc))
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
            people = get_people(sheet)
            if any(str(p.get("email", "")).strip().lower() == email.strip().lower() for p in people):
                st.error("This email address is already registered.")
            elif any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people):
                st.error("Registration is closed because the draw has already happened.")
            else:
                sheet.append_row([name.strip(), email.strip().lower(), address.strip(),
                                  interests.strip(), wishlist.strip(), avoid.strip(), "", ""])
                st.success("Registration saved. The organiser will notify everyone after the draw.")

with admin_tab:
    st.subheader("Organiser controls")
    password = st.text_input("Admin password", type="password")
    expected = st.secrets.get("admin", {}).get("password", "")
    if password and expected and password == expected:
        people = get_people(sheet)
        st.metric("Registered participants", len(people))
        if people:
            st.dataframe([{k: p.get(k, "") for k in HEADERS[:6]} for p in people],
                         use_container_width=True, hide_index=True)
        drawn = any(str(p.get("drawn", "")).strip().lower() == "yes" for p in people)
        if drawn:
            st.success("The draw is complete. A second draw is disabled.")
        else:
            st.warning("Review the participant list. The draw cannot be undone in this app.")
            confirm = st.checkbox("I have reviewed the list and confirm the draw.")
            if st.button("Generate assignments and email participants",
                         disabled=(len(people) < 2 or not confirm)):
                order = list(range(len(people)))
                receivers = order[:]
                for _ in range(10000):
                    random.shuffle(receivers)
                    if all(i != receivers[i] for i in order):
                        break
                else:
                    st.error("Could not create a valid draw.")
                    st.stop()
                # Save the complete draw before sending any email, preventing accidental redraws.
                for giver_idx, receiver_idx in enumerate(receivers):
                    sheet.update_cell(giver_idx + 2, 7, people[receiver_idx]["name"])
                    sheet.update_cell(giver_idx + 2, 8, "yes")
                sent, failed = 0, []
                for giver_idx, receiver_idx in enumerate(receivers):
                    try:
                        send_assignment(people[giver_idx]["email"],
                                        people[giver_idx]["name"], people[receiver_idx])
                        sent += 1
                    except Exception:
                        failed.append(people[giver_idx]["email"])
                st.success(f"Draw saved. Emails sent: {sent}/{len(people)}.")
                if failed:
                    st.error("Email delivery failed for: " + ", ".join(failed) +
                             ". Assignments remain saved; do not run the draw again.")
    elif password and not expected:
        st.error("Admin password is not configured in Streamlit secrets.")
    elif password:
        st.error("Incorrect admin password.")

st.caption("Only the organiser can run the draw. Each participant receives only their own assignment by email.")
