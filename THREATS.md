# THREATS.md

How someone could try to reach a document that is not theirs, and what stops
each attempt. Test names are in `tests/` (run `pytest -v`). Where I have no
automated test I say "none".

## Where the checks live

- Every document route calls `authorize(user, doc_id, action)` in `app/authz.py`
  before it touches any data. No route has its own access logic.
- A stranger gets **404** (so the document's existence is not revealed). Someone
  with a grant who tries something the grant does not allow gets **403**.
- Revoke deletes the `Grant` row. `authorize()` reads the database on every
  request, so there is no cache, no share token and no signed URL to outlive it.
- Every action writes one audit row in the same database transaction. Rows are
  hash-chained, and a PostgreSQL trigger refuses UPDATE, DELETE and TRUNCATE.

## Threats and defences

| # | Attack | What stops it | Test |
|---|--------|---------------|------|
| 1 | Change the document id in the URL (G1) | `authorize()` returns 404 when the user has no grant, for all five actions | `test_g1_stranger_gets_404`, `test_g1_stranger_cannot_reach_by_url` |
| 2 | Guess ids that do not exist | A missing document gives the same 404 as a private one | `test_g1_missing_document_is_404` |
| 3 | Request a document without logging in | `@login_required` redirects to login, no content sent | `test_g1_anonymous_gets_redirected_not_content` |
| 4 | Skip the UI and call the URL directly | All checks are on the server; hiding a link is only convenience | `test_g3_view_only_user_cannot_download_over_http` |
| 5 | Reuse an old link or id after revoke (G2) | Grant row is deleted; next request finds no grant and gets 404 | `test_g2_revoke_is_immediate`, `test_g2_access_stops_the_moment_grant_is_removed`, `test_g2_revoke_over_http_is_immediate` |
| 6 | Use browser Back or a cached copy after revoke | `Cache-Control: no-store` on view and download | none (manual check only) |
| 7 | View-only user downloads (G3) | Grant level is checked; `view` cannot do `download`, gets 403 | `test_g3_view_grant_cannot_download`, `test_g3_view_only_user_cannot_download_over_http` |
| 8 | Grant holder or stranger shares, revokes or deletes (G4) | `share`, `revoke`, `delete`, `audit` are owner-or-admin only | `test_g4_grant_holder_cannot_manage`, `test_g4_stranger_cannot_manage`, `test_g4_non_owner_cannot_share_revoke_delete_or_manage` |
| 9 | Pretend to be another owner when uploading | `owner_id` comes from the session, never from the form | `test_upload_is_private_and_audited` (checks the upload is private; does not send a forged field) |
| 10 | Bad share input (level `admin`, unknown user, sharing with self) | Level whitelist and user checks; nothing is written | `test_invalid_share_requests_write_nothing` |
| 11 | A typo in an action name in future code | `authorize()` raises an error instead of allowing (fail closed) | `test_unknown_action_fails_closed` |
| 12 | Admin reads confidential content | Admin can manage sharing but gets 404 on view and download (by design) | `test_admin_manages_but_cannot_read`, `test_admin_can_revoke_but_still_cannot_read` |
| 13 | Edit or delete audit rows through the app | No such routes exist; POST, PUT, PATCH, DELETE return 405 | `test_no_http_way_to_edit_or_delete_audit_rows` |
| 14 | Edit or delete audit rows directly in the database | Trigger refuses UPDATE, DELETE, TRUNCATE | `test_g5_database_itself_refuses_update_delete_truncate` (needs `TEST_DATABASE_URL`) |
| 15 | Quietly change a row after dropping the trigger | Hash chain: `verify_chain()` reports the first broken row | `verify_chain() == (True, None)` is asserted in several tests; a deliberately tampered row is not tested yet |
| 16 | Gaps in the trail | Each action writes exactly one row, in the same transaction as the action | `test_g5_view_and_download_write_exactly_one_audit_row_each`, `test_g5_share_and_revoke_write_exactly_one_audit_row_each` |
| 17 | Delete a document to erase its history | `audit_log` has no foreign keys, so rows survive | `test_delete_removes_document_and_grants_but_audit_survives` |
| 18 | Read someone else's audit trail | Document trail is owner or admin only; the global trail is scoped to the viewer | `test_only_owner_or_admin_can_read_a_document_trail`, `test_global_trail_is_scoped_to_the_viewer` |
| 19 | CSRF on share, revoke, delete, upload | Flask-WTF token on every POST form; SameSite=Lax cookie | none (CSRF is switched off in tests; checked by hand) |
| 20 | Uploaded HTML or SVG running script (stored XSS) | Only PDF, PNG, JPEG, GIF, TXT open inline; everything else is a download; `nosniff` header; Jinja escapes output | none (manual check only) |
| 21 | SQL injection | All queries use SQLAlchemy with bound parameters | none |
| 22 | Password theft from a database leak | Passwords are stored hashed (Werkzeug) | none |
| 23 | Learn which usernames exist from the login page | One generic message for any failed login |none (code uses one generic message; `test_login_with_email_or_username` only checks that a wrong password fails) |
| 24 | Steal the session cookie | HttpOnly, SameSite=Lax, Secure on the live site | none |
| 25 | Huge uploads | `MAX_CONTENT_LENGTH` is 5 MB | none |
| 26 | Take over an account through "forgot password" | The reset link is sent only by email and never shown on screen. Only the SHA-256 hash of the token is stored | `test_reset_changes_password_once_and_is_audited` |
| 27 | Reuse a reset link, or use an old one | One use only (`used_at`), 30-minute expiry, a new request deletes older unused links | `test_reset_changes_password_once_and_is_audited`, `test_expired_or_fake_reset_link_is_refused`, `test_new_request_kills_the_old_link` |
| 28 | Find out which emails have accounts | `/forgot` gives the same message for known and unknown emails; signup does say "already in use" (see gaps) | `test_forgot_answer_is_the_same_for_unknown_email_and_sends_nothing` |
| 29 | Register an account with a bad or duplicate email | Format check, unique constraint `uq_users_email` | `test_signup_rejects_bad_or_duplicate_email` |

## Known gaps (not fixed)

- Denied attempts (403 or 404) are not written to the audit log.
- The app connects to PostgreSQL as a powerful user. That user could drop the
  trigger. The hash chain would show it, but the trigger could not prevent it.
  A separate database role with only INSERT and SELECT on `audit_log` would fix this.
- After a document is deleted, the owner's audit page no longer shows other
  people's rows about it (admin still sees everything).
- No rate limiting on login or on "forgot password".
- Changing a password through reset does not log out sessions that are already open.
- Signup tells a visitor that a username or email is already in use, so account
  existence can be learned there. The reset page does not leak it, but a slightly
  different response time for known emails could.
- Live email sending needs a Brevo key. Without it the reset link only appears in
  the server log (`MAIL NOT CONFIGURED`). <!-- update if you set up Brevo -->
- No account creation path for an admin yet. <!-- update if you add the command -->
- Free hosting: the service sleeps when idle (first request can take about a
  minute) and the free database expires on 6 January 2027.