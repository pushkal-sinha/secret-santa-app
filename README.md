# Secret Santa

A simple Streamlit Secret Santa app for groups of 20–50 people.

## Features
- Participant registration: name, email, delivery address, interests, wishlist and things not to gift.
- Password-protected organiser area.
- Only the organiser can run the draw; participants cannot generate assignments.
- Each participant is assigned exactly one other participant; no self-assignments.
- Assignments are saved in Google Sheets before individual email notifications are sent through Resend.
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
1. Create a Google Cloud project and enable the Google Sheets API. The app opens the spreadsheet by ID, so it does not need to search Drive by spreadsheet title.
2. Create a service account and download its JSON key.
3. Create a Google spreadsheet and share it with the service-account email as an Editor.
4. Copy the JSON key fields into the `gcp_service_account` section in Streamlit secrets.
5. Copy the ID from the spreadsheet URL (the text between `/d/` and `/edit`) into `app.spreadsheet_id` in Streamlit secrets. The app opens the spreadsheet directly by ID.

## Resend email setup
1. Create a Resend account and generate an API key with email-sending permission.
2. Put the key in `email.resend_api_key` in Streamlit secrets. Never commit it to GitHub.
3. Set `email.sender` to a sender address verified in Resend.
4. Resend's onboarding sender is intended for testing and has recipient restrictions. To email all participants, verify a domain you control in Resend and use an address on that domain as the sender.

## Deploy
Deploy this repository with Streamlit Community Cloud and add the secrets from your local `.streamlit/secrets.toml` in the app's **Advanced settings / Secrets** field.

## Important
- Never commit real credentials, participant data, or a populated spreadsheet.
- Google Sheets is the persistent data store.
- The draw is permanent in this starter. Back up the spreadsheet before running it.
- The draw is saved before email delivery. If email delivery fails, assignments remain saved; do not rerun the draw. Resolve the sender/API issue and arrange secure delivery for affected participants.
