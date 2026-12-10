# TrustVault

A secure document-sharing app. People upload confidential files and share them
with specific users as **view** or **download**. Access is checked on the server
on every request, revoking access takes effect immediately, and every
security-relevant action is written to an append-only, hash-chained audit trail.

**Live:** https://trustvault-r2wa.onrender.com
(free hosting: the first request after a quiet period can take about a minute)

## What it does

- Sign up (username, email, password), log in with email or username, log out
- Forgot password: a one-time reset link, valid for 30 minutes, sent by email
- Upload a file (private to the owner until shared)
- Share with another user at `view` or `download` level, and revoke at any time
- Delete a document (owner or admin)
- Read-only audit pages for owners and admins

## The five guarantees and where they are enforced

| | Guarantee | Where |
|---|---|---|
| G1 | No access without permission (stranger gets 404) | `authorize()` in `app/authz.py`, called by every document route |
| G2 | Revoke is immediate | Revoke deletes the grant row; `authorize()` reads the database every request |
| G3 | View and download are different levels | Grant level checked; a view-only user gets 403 on download |
| G4 | Only the owner (or admin) manages sharing | `share`, `revoke`, `delete`, `audit` are owner-or-admin actions |
| G5 | Tamper-evident audit trail | SHA-256 hash chain, one row per action in the same transaction, PostgreSQL trigger refusing UPDATE, DELETE, TRUNCATE |

See `THREATS.md` for the attacks considered, what stops each one, which test
covers it, and the gaps I did not fix.

## Tech stack

Python, Flask 3.1, Jinja2, PostgreSQL, Flask-SQLAlchemy, Flask-Migrate,
psycopg 3, Flask-Login, Flask-WTF (CSRF), Werkzeug password hashing, pytest,
gunicorn, hosted on Render.

## Run it locally (Windows PowerShell)

Needs Python 3.13 or newer and PostgreSQL.

```powershell
git clone https://github.com/peddamarla-kavya/TrustVault.git
cd TrustVault
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Create an empty PostgreSQL database named `trustvault`, then edit `.env`
(see `.env.example`) so `DATABASE_URL` points to it and `SECRET_KEY` is a long
random string. Then:

```powershell
$env:FLASK_APP="run.py"
flask db upgrade
python run.py
```

Open http://127.0.0.1:5000 and sign up.

On Linux or macOS use `source venv/bin/activate` and `export FLASK_APP=run.py`.

## Run the tests

```powershell
pytest -v
```

47 tests. App tests use an in-memory SQLite database. The trigger test
(`test_audit_trigger.py`) needs `TEST_DATABASE_URL` set to a PostgreSQL
database whose name ends in `_test`; without it that one test is skipped.

## Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Signs session cookies and CSRF tokens |
| `APP_URL` | Base URL used in password-reset emails |
| `BREVO_API_KEY`, `MAIL_SENDER` | Optional. Send reset emails through Brevo's HTTPS API. If unset, the reset link is written to the server log instead |
| `TEST_DATABASE_URL` | Optional. PostgreSQL test database for the trigger test |

## Deploying (Render)

Build command installs requirements and runs `flask db upgrade`; start command
is gunicorn. Set the variables above in the service environment.

## Limits

Honest list in `THREATS.md` under "Known gaps". Main ones: denied attempts are
not audited, the app's database user could drop the