# MerryMaker — Secret Santa

A custom HTML/CSS/JavaScript Secret Santa site with a Python API, deployed as one Vercel project.

## Features
- Responsive Christmas-themed participant registration.
- Participant fields: name, email, delivery address, interests, wishlist and things not to gift.
- Password-protected organiser dashboard.
- Only the organiser can view registrations and initiate the draw.
- One-to-one assignments with no self-assignment.
- Assignments are saved to Google Sheets before individual Resend emails are sent.
- A permanent one-time draw safeguard.

## Deploy to Vercel
1. Push this repository to GitHub.
2. In Vercel, choose Add New → Project, import pushkal-sinha/secret-santa-app, and keep the project root at the repository root.
3. Vercel detects the static site and Python function in api/index.py. No build command is needed.
4. Add the environment variables below under Project → Settings → Environment Variables for Production. Add Preview variables only if you intentionally want test deployments.
5. Deploy. Your site will be available at the Vercel URL.

## Required Vercel environment variables
- GOOGLE_SERVICE_ACCOUNT_JSON — complete Google service-account JSON key on one line.
- GOOGLE_SHEET_ID — the ID between /d/ and /edit in your Google Sheet URL.
- ADMIN_PASSWORD — a strong, unique organiser password.
- ADMIN_SESSION_SECRET — a separate random secret, at least 32 characters.
- RESEND_API_KEY — your Resend API key.
- RESEND_FROM — a sender address verified in Resend.

Do not put these values in HTML, JavaScript, or GitHub. Do not commit a populated .env file or participant data.

Create a session secret locally with:
python -c "import secrets; print(secrets.token_urlsafe(48))"

## Google Sheet
Keep the existing worksheet and its exact first-row headers:
name,email,address,interests,wishlist,avoid_gifts,assigned_to,drawn

The Google service-account email must have Editor access to the spreadsheet. The Google Sheets API must be enabled in the Google Cloud project.

## Resend
Use a sender address verified in your Resend account. The onboarding@resend.dev sender is testing-only and recipient-restricted, so it is not suitable for a real group exchange.

## Local development
Install dependencies with pip install -r requirements.txt. Set the six environment variables listed above, then run the static frontend and Python API using Vercel CLI:
npm i -g vercel
vercel dev

## Important behaviour and safety
- The organiser password and Google/Resend credentials are checked only by the Python API. The browser never receives them.
- The admin session is signed server-side and expires after six hours. It is held in page memory and is not persisted in browser storage.
- The draw is permanent. The API saves the complete assignment range in one Google Sheets update before attempting email delivery.
- If some emails fail, the draw remains saved. Do not run the draw again; resolve the Resend sender/API issue and arrange delivery for the affected participants.
- The app does not expose assigned_to values to the browser.
- Keep the spreadsheet restricted to the organiser and service account. Participants receive only their own assignment by email.
