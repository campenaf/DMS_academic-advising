
# DMS Academic Advising Portal

A lightweight Flask web application for the Department of Mathematics and Statistics.

## Features

- Student submission form
- Upload of PDF/DOC/DOCX advising slips
- Adviser password-protected dashboard
- Download of submitted advising slips
- Upload of signed advising slips
- Email of signed forms back to each student's email address
- SQLite submission tracking
- DMS/DLSU-styled interface
- Advising slip template download

## 1. Install

Python 3.10+ is recommended.

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## 2. Configure environment variables

Set a strong Flask secret and adviser access code.

### Windows PowerShell

```powershell
$env:FLASK_SECRET_KEY="replace-with-a-long-random-secret"
$env:ADVISER_PASSWORD="replace-with-a-strong-adviser-code"

$env:SMTP_HOST="smtp.example.edu"
$env:SMTP_PORT="587"
$env:SMTP_USER="dms@example.edu"
$env:SMTP_PASSWORD="your-smtp-password-or-app-password"
$env:SMTP_FROM="dms@example.edu"
$env:SMTP_USE_TLS="true"
```

### macOS/Linux

```bash
export FLASK_SECRET_KEY="replace-with-a-long-random-secret"
export ADVISER_PASSWORD="replace-with-a-strong-adviser-code"

export SMTP_HOST="smtp.example.edu"
export SMTP_PORT="587"
export SMTP_USER="dms@example.edu"
export SMTP_PASSWORD="your-smtp-password-or-app-password"
export SMTP_FROM="dms@example.edu"
export SMTP_USE_TLS="true"
```

For DLSU deployment, use the SMTP settings approved by ITS. If the account is hosted on Google Workspace or Microsoft 365, use the institutionally approved SMTP/app-authentication method rather than a normal account password.

## 3. Run

```bash
python app.py
```

Open:

- Student portal: http://127.0.0.1:5000/
- Adviser portal: http://127.0.0.1:5000/adviser/login

## Default adviser code for local testing

If `ADVISER_PASSWORD` is not set, the app uses:

`dms-adviser`

Change this before deployment.

## Production deployment notes

This is a working prototype, not a production-hardened university system. Before institutional deployment:

- Put it behind DLSU SSO or another approved identity provider.
- Use HTTPS only.
- Store files outside the public web root.
- Encrypt sensitive data at rest where required.
- Add role-based access control if multiple advisers should only see their own students.
- Define data-retention and deletion rules.
- Maintain audit logs.
- Add malware scanning for uploads.
- Use an approved mail relay or API.
- Obtain ITS / Data Protection Office review before handling production student records.

A production server should use a WSGI server (for example Gunicorn or Waitress) rather than Flask's built-in development server.
