# Secret Santa

A simple Streamlit Secret Santa app for groups of 20–50 people.

## Features
- Participant registration: name, email, delivery address, interests, wishlist and things not to gift.
- Password-protected organiser area.
- Only the organiser can run the draw; participants cannot generate assignments.
- Each participant is assigned exactly one other participant; no self-assignments.
- Assignments are saved in Google Sheets before individual email notifications are sent.
- Red-and-white interface.

## Requirements
Python 3.10 or newer (Python 3.11 recommended).

## Run locally
1. Clone this repository.
2. Create and activate a virtual environment.
3. Install dependencies: `pip install -r requirements.txt`.
4. Create `.streamlit/secrets.toml` using `.streamlit/secrets.toml.example` as a template.
5. Run `streamlit run app.py`.

## Google Sheets setup
1. Create a Google Cloud project and enable the Google Sheets API.
2. Create a service account.
3. Create a Google spreadsheet and share it with the service-account email as an Editor.
4. Add the service-account JSON fields to the `gcp_service_account` section in Streamlit secrets.
5. Set `app.spreadsheet_name` to the exact spreadsheet title.

## Email setup
Configure SMTP credentials in Streamlit secrets. For Gmail, use a Google App Password, not your normal account password.

## Deploy
Deploy this repository with Streamlit Community Cloud and add the same secrets in the app's deployment settings.

## Important
- Never commit real credentials, participant data, or a populated spreadsheet.
- Google Sheets is the persistent data store.
- The draw is permanent in this starter. Back up the spreadsheet before running it.
- If email delivery fails after the draw, assignments remain saved. Do not rerun the draw; follow up securely with affected participants.
