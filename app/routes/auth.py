import re
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import User
from .. import audit

bp = Blueprint("auth", __name__)
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,32}$")


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        if not USERNAME_RE.match(username):
            flash("Username: 3-32 letters, numbers or underscore.")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.")
        elif User.query.filter_by(username=username).first():
            flash("That username is taken.")
        else:
            user = User(username=username)
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.flush()              # gives user.id
                audit.log("signup", actor=user)
                db.session.commit()             # user + audit row, together
            except IntegrityError:
                db.session.rollback()
                flash("That username is taken.")
                return render_template("signup.html")
            flash("Account created. Please log in.")
            return redirect(url_for("auth.login"))
    return render_template("signup.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            audit.log("login", actor=user)
            db.session.commit()
            return redirect(url_for("home"))
        audit.log("login_failed", actor_name=username[:64])
        db.session.commit()
        flash("Invalid username or password.")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))