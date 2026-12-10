# Secret Santa — Secret Santa

A custom HTML/CSS/JavaScript Secret Santa site with a Python API, deployed as one Vercel project.

## Features
- Responsive Christmas-themed participant registration.
- Participant fields: name, email, delivery address, interests, wishlist and things not to gift.
- Password-protected organiser dashboard.
- Only the organiser can view registrations and initiate the draw.
- One-to-one assignments with no self-assignment.
- Assignments are saved to Google Sheets before individual Resend emails are sent.
- A permanent one-time draw safeguard.
- Post-exchange feedback invitations with private, one-use participant links.
- Feedback ratings for overall gift satisfaction, thoughtfulness, interest match and delivery, plus optional comments..

## Deploy to Vercel
1. Import `pushkal-sinha/secret-santa-app` into Vercel and keep the project root at the repository root.
2. Add the environment variables below under Project → Settings → Environment Variables.
3. Deploy. No build command is required.

## Environment variables — keep the Streamlit key names

Vercel stores environment variables as individual flat key/value pairs. Add these names exactly as written; use the values you already copied from Streamlit:

- `password` — value from Streamlit `[admin].password`
- `spreadsheet_id` — value from Streamlit `[app].spreadsheet_id` (use the ID, not the spreadsheet name)
- `resend_api_key` — value from Streamlit `[email].resend_api_key`
- `sender` — value from Streamlit `[email].sender`
- `type`
- `project_id`
- `private_key_id`
- `private_key`
- `client_email`
- `client_id`
- `token_uri`
- `auth_uri`
- `auth_provider_x509_cert_url`
- `client_x509_cert_url`

The last ten Google fields are the individual values from Streamlit's `[gcp_service_account]` section. Keep the private key's line breaks intact when entering it in Vercel.

Optional: add `admin_session_secret` with a separate random value for signing admin sessions. If omitted, the API uses the admin password as the signing secret. Generate a separate value locally with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Do not put these values in HTML, JavaScript, or GitHub. Do not commit a populated `.env` file or participant data.

## Google Sheet
Keep the existing worksheet and its exact first-row headers:
`name,email,address,interests,wishlist,avoid_gifts,assigned_to,drawn,feedback_token,feedback_invite_sent,feedback_submitted_at,gift_loved,gift_rating,thoughtfulness_rating,wishlist_match,delivery_rating,feedback_comments`.

The API automatically appends the feedback columns to an existing sheet that still has the original eight headers.

The Google service-account email must have Editor access to the spreadsheet. The Google Sheets API must be enabled in the Google Cloud project.

## Resend
Use a sender address verified in your Resend account. The `onboarding@resend.dev` sender is testing-only and recipient-restricted, so it is not suitable for a real group exchange.

## Local development
Install dependencies with `pip install -r requirements.txt`, set the same environment variables, then run:
```bash
npm i -g vercel
vercel dev
```

## Important behaviour and safety
- The organiser password and Google/Resend credentials are checked only by the Python API. The browser never receives them.
- The admin session is signed server-side and expires after six hours. It is held in page memory and is not persisted in browser storage.
- The draw is permanent. The API saves the complete assignment range in one Google Sheets update before attempting email delivery.
- If some emails fail, the draw remains saved. Do not run the draw again; resolve the Resend sender/API issue and arrange delivery for the affected participants.
- The app does not expose `assigned_to` values to the browser.
- After everyone has received their gifts, the organiser can use **Send feedback invitations** in the dashboard. Each participant receives a private, one-use link; successful invitations are tracked so retries only target failed sends.
- Feedback is accepted only for a valid invitation token, can be submitted once, and is saved in the participant's own Google Sheet row.
- Keep the spreadsheet restricted to the organiser and service account. Participants receive only their own assignment by email.
