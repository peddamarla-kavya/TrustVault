# PROMPTS.md

Where the AI was wrong while I built TrustVault, and what I did about it.
Tool used: Claude. Commit links work once the repository is public.

## 1. Command written for the wrong shell
- **Date:** 4 Dec 2026
- **Area:** setup
- **What I asked:** How to run the Flask migration commands.
- **What the AI gave:** `set FLASK_APP=run.py`, which is Command Prompt syntax.
- **What was wrong:** My VS Code terminal is PowerShell, where `set` does not
  create an environment variable, so `flask db` could not find the app.
- **What I did instead:** Used `$env:FLASK_APP="run.py"`.
- **How I know it is fixed:** `flask db migrate` detected my four tables.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/e487d3d

## 2. Two different Postgres drivers mixed together
- **Date:** 4 Dec 2026
- **Area:** setup
- **What I asked:** Which packages to install for Flask and PostgreSQL.
- **What the AI gave:** `psycopg2-binary`, and later a `postgresql+psycopg://`
  database URL, which needs a different package (`psycopg`).
- **What was wrong:** The URL asked for a driver I had not installed:
  `ModuleNotFoundError: No module named 'psycopg'`.
- **What I did instead:** Installed `psycopg[binary]`, then removed the unused
  `psycopg2-binary`.
- **How I know it is fixed:** `flask db upgrade` created the tables, and the
  Render build worked with the final requirements.txt.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/e487d3d

## 3. Table named "user" is reserved in PostgreSQL
- **Date:** 4 Dec 2026
- **Area:** setup
- **What I asked:** Database models for users, documents, grants and audit log.
- **What the AI gave:** A first model draft with a table called `user`.
- **What was wrong:** `user` is a reserved word in PostgreSQL and breaks queries.
- **What I did instead:** Renamed it to `users` (and the other tables to plurals).
- **How I know it is fixed:** Migration ran and all tests pass on Postgres.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/f4004fd

## 4. Audit hash broke when the timestamp lost its timezone
- **Date:** 5 Dec 2026
- **Area:** audit trail
- **What I asked:** An audit log where each row stores the hash of the previous row.
- **What the AI gave:** audit.py whose `_ts()` helper calls
  `dt.astimezone(timezone.utc)` before hashing the timestamp.
- **What was wrong:** SQLite returns datetimes without a timezone, so Python
  treats them as local time. The hash computed on read then differs from the one
  written, and `verify_chain()` would report tampering on untouched rows.
  Postgres keeps the timezone, so only my SQLite tests would show it.
- **What I did instead:** If the datetime has no tzinfo, set it to UTC first.
- **How I know it is fixed:** The audit test ends with
  `verify_chain() == (True, None)`; on Postgres, 17 rows and the chain is intact.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/52fbd73

## 5. requirements.txt saved as UTF-16
- **Date:** 5 Dec 2026
- **Area:** setup
- **What I asked:** How to create requirements.txt for deployment.
- **What the AI gave:** `pip freeze > requirements.txt`.
- **What was wrong:** In Windows PowerShell this writes UTF-16. Git treated the
  file as binary and `findstr` could not read it, so Render could not use it.
- **What I did instead:** `pip freeze | Set-Content -Encoding ascii requirements.txt`.
- **How I know it is fixed:** `git show HEAD:requirements.txt` now prints the
  psycopg and gunicorn lines, and Render built successfully.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/5d585a7