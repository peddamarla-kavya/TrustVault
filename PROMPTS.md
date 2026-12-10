# PROMPTS.md

Where the AI was wrong while I built TrustVault, and what I did about it.
Tool used: Claude. Commit links work once the repository is public.

## 1. Command written for the wrong shell
- **Date:** 4 Dec 2026
- **Area:** setup
- **What I asked:** How to run the Flask migration commands on my Windows laptop.
- **What the AI gave:** `set FLASK_APP=run.py`, which is Command Prompt syntax.
- **What was wrong:** My VS Code terminal is PowerShell, where `set` does not
  create an environment variable. The command would have left `flask db`
  unable to find the app.
- **What I did instead:** I noticed the command was for the wrong shell before
  running it, and used the PowerShell version: `$env:FLASK_APP="run.py"`.
- **How I know it is fixed:** `flask db migrate` detected my four tables.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/e487d3d

## 2. Two different Postgres drivers mixed together
- **Date:** 4 Dec 2026
- **Area:** setup
- **What I asked:** I pasted the `No module named 'psycopg'` error and asked the
  AI to explain it simply.
- **What the AI gave:** `psycopg2-binary` earlier, and later a
  `postgresql+psycopg://` database URL, which needs a different package
  (`psycopg`).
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
- **What I asked:** I asked for the database models for users, documents,
  grants and the audit log.
- **What the AI gave:** A first model draft with a table called `user`.
- **What was wrong:** `user` is a reserved word in PostgreSQL and breaks queries.
- **What I did instead:** The AI corrected it to `users` (and the other tables
  to plurals) before I ran the migration, so the reserved name never reached
  my database. I used the corrected models.
- **How I know it is fixed:** The migration ran on PostgreSQL and created
  `users`, `documents`, `grants` and `audit_log`.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/f4004fd

## 4. Audit hash broke when the timestamp lost its timezone
- **Date:** 5 Dec 2026
- **Area:** audit trail
- **What I asked:** I asked for the next step: upload, view and download, with
  an audit entry for each.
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
- **What I asked:** How to get the project ready for Render.
- **What the AI gave:** `pip freeze > requirements.txt`.
- **What was wrong:** In Windows PowerShell this writes UTF-16. Git treated the
  file as binary and `findstr` could not read it, so Render could not use it.
- **What I did instead:** `pip freeze | Set-Content -Encoding ascii requirements.txt`.
- **How I know it is fixed:** `git show HEAD:requirements.txt` now prints the
  psycopg and gunicorn lines, and Render built successfully.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/5d585a7

## 6. A paste-over of base.html broke every page, and my tests caught it
- **Date:** 9 Dec 2026
- **Area:** testing (audit pages)
- **What I asked:** I asked for email login, a show-password checkbox and a
  forgot-password flow.
- **What the AI gave:** Full replacement files for login.html and signup.html,
  and a small script for base.html with the instruction to add it before
  `</body>`.
- **What was wrong:** The other templates were "select all, paste", and I did
  the same on base.html. That replaced the whole layout, so every page came out
  as only the script tag (293 bytes). It was my mistake in applying the
  instruction, not wrong code from the AI, but nothing else would have shown it
  before I pushed.
- **What I did instead:** I ran `pytest -q` before committing. Three tests in
  `test_audit_view.py` failed because the audit pages no longer contained the
  audit rows. I restored the full base.html with the script placed before
  `</body>`.
- **How I know it is fixed:** `pytest -q` went back to 41 passed, then 47 passed
  after I added the six account and reset tests. The live site was checked after
  the deploy. Email login, the show-password checkbox and the forgot link all work.
- **Commit:** https://github.com/peddamarla-kavya/TrustVault/commit/c536e2a