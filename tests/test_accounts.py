import re
from datetime import datetime, timedelta, timezone
import app.routes.auth as auth_routes
from app.audit import verify_chain
from app.extensions import db
from app.models import AuditLog, PasswordReset, User


def signup(c, username, email, pw="password123"):
    return c.post("/signup", data={"username": username, "email": email, "password": pw})


def login(app, who, pw="password123"):
    return app.test_client().post("/login", data={"identifier": who, "password": pw})


def capture_mail(monkeypatch):
    sent = []
    monkeypatch.setattr(auth_routes, "send_email",
                        lambda to, subject, text: sent.append((to, text)) or True)
    return sent


def token_from(sent):
    return re.search(r"/reset/([\w-]+)", sent[-1][1]).group(1)


def test_login_with_email_or_username(web):
    assert signup(web.test_client(), "kavya", "Kavya@Example.com").status_code == 302
    assert login(web, "kavya@example.com").status_code == 302      # email, any case
    assert login(web, "KAVYA@EXAMPLE.COM").status_code == 302
    assert login(web, "kavya").status_code == 302                  # old accounts keep working
    assert login(web, "kavya@example.com", "wrong-password").status_code == 200


def test_signup_rejects_bad_or_duplicate_email(web):
    c = web.test_client()
    assert signup(c, "kavya", "not-an-email").status_code == 200
    assert signup(c, "kavya", "k@example.com").status_code == 302
    assert signup(c, "other", "k@example.com").status_code == 200   # email already used
    with web.app_context():
        assert User.query.count() == 1


def test_forgot_answer_is_the_same_for_unknown_email_and_sends_nothing(web, monkeypatch):
    sent = capture_mail(monkeypatch)
    c = web.test_client()
    signup(c, "kavya", "k@example.com")
    known = c.post("/forgot", data={"email": "k@example.com"}, follow_redirects=True)
    unknown = c.post("/forgot", data={"email": "nobody@example.com"}, follow_redirects=True)
    assert b"reset link has been sent" in known.data
    assert b"reset link has been sent" in unknown.data
    assert len(sent) == 1                                           # only the real account
    with web.app_context():
        assert AuditLog.query.filter_by(action="password_reset_requested").count() == 1


def test_reset_changes_password_once_and_is_audited(web, monkeypatch):
    sent = capture_mail(monkeypatch)
    c = web.test_client()
    signup(c, "kavya", "k@example.com")
    c.post("/forgot", data={"email": "k@example.com"})
    token = token_from(sent)
    assert c.post(f"/reset/{token}", data={"password": "newpassword99"}).status_code == 302
    assert login(web, "k@example.com", "password123").status_code == 200      # old fails
    assert login(web, "k@example.com", "newpassword99").status_code == 302
    c.post(f"/reset/{token}", data={"password": "another12345"})              # reuse
    assert login(web, "k@example.com", "another12345").status_code == 200
    assert login(web, "k@example.com", "newpassword99").status_code == 302
    with web.app_context():
        assert AuditLog.query.filter_by(action="password_reset").count() == 1
        assert verify_chain() == (True, None)


def test_expired_or_fake_reset_link_is_refused(web, monkeypatch):
    sent = capture_mail(monkeypatch)
    c = web.test_client()
    signup(c, "kavya", "k@example.com")
    c.post("/forgot", data={"email": "k@example.com"})
    token = token_from(sent)
    with web.app_context():
        row = PasswordReset.query.one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.session.commit()
    c.post(f"/reset/{token}", data={"password": "newpassword99"})
    c.post("/reset/not-a-real-token", data={"password": "newpassword99"})
    assert login(web, "k@example.com", "password123").status_code == 302      # unchanged


def test_new_request_kills_the_old_link(web, monkeypatch):
    sent = capture_mail(monkeypatch)
    c = web.test_client()
    signup(c, "kavya", "k@example.com")
    c.post("/forgot", data={"email": "k@example.com"})
    first = token_from(sent)
    c.post("/forgot", data={"email": "k@example.com"})
    c.post(f"/reset/{first}", data={"password": "newpassword99"})
    assert login(web, "k@example.com", "password123").status_code == 302      # first link is dead