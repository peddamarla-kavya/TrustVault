import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import User, PasswordReset
from ..mail import send_email
from .. import audit

bp = Blueprint("auth", __name__)
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
RESET_MINUTES = 30


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not USERNAME_RE.match(username):
            flash("Username: 3-32 letters, numbers or underscore.")
        elif not EMAIL_RE.match(email) or len(email) > 254:
            flash("Enter a valid email address.")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.")
        elif User.query.filter((User.username == username) | (User.email == email)).first():
            flash("That username or email is already in use.")
        else:
            user = User(username=username, email=email)
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.flush()              # gives user.id
                audit.log("signup", actor=user)
                db.session.commit()             # user + audit row, together
            except IntegrityError:
                db.session.rollback()
                flash("That username or email is already in use.")
                return render_template("signup.html")
            flash("Account created. Please log in.")
            return redirect(url_for("auth.login"))
    return render_template("signup.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = (request.form.get("identifier")
                      or request.form.get("username") or "").strip().lower()
        password = request.form.get("password", "")
        if "@" in identifier:
            user = User.query.filter_by(email=identifier).first()
        else:
            user = User.query.filter_by(username=identifier).first()
        if user and user.check_password(password):
            login_user(user)
            audit.log("login", actor=user)
            db.session.commit()
            return redirect(url_for("home"))
        audit.log("login_failed", actor_name=identifier[:64])
        db.session.commit()
        flash("Invalid email/username or password.")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first() if EMAIL_RE.match(email) else None
        if user:
            # older unused links stop working
            PasswordReset.query.filter_by(user_id=user.id, used_at=None).delete()
            token = secrets.token_urlsafe(32)
            db.session.add(PasswordReset(
                user_id=user.id,
                token_hash=_hash(token),               # only the hash is stored
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=RESET_MINUTES),
            ))
            audit.log("password_reset_requested", actor=user)
            db.session.commit()
            base = os.environ.get("APP_URL", "http://127.0.0.1:5000").rstrip("/")
            send_email(user.email, "Reset your TrustVault password",
                       f"Open this link within {RESET_MINUTES} minutes to set a new password:\n"
                       f"{base}/reset/{token}\n\nIf you did not ask for this, ignore this email.")
        # same answer whether or not the email exists
        flash(f"If that email has an account, a reset link has been sent. "
              f"It works for {RESET_MINUTES} minutes.")
        return redirect(url_for("auth.login"))
    return render_template("forgot.html")


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    row = PasswordReset.query.filter_by(token_hash=_hash(token)).first()
    now = datetime.now(timezone.utc)
    expires = row.expires_at if row else None
    if expires is not None and expires.tzinfo is None:      # SQLite drops the timezone
        expires = expires.replace(tzinfo=timezone.utc)
    if row is None or row.used_at is not None or expires < now:
        flash("This reset link is invalid or has expired.")
        return redirect(url_for("auth.forgot"))
    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return render_template("reset.html")
        user = db.session.get(User, row.user_id)
        user.set_password(password)
        row.used_at = now                                    # one use only
        audit.log("password_reset", actor=user)
        db.session.commit()
        flash("Password changed. Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("reset.html")