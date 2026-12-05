from io import BytesIO
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_file, Response)
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer
from werkzeug.utils import secure_filename
from ..extensions import db
from ..models import Document, Grant, User
from ..authz import authorize
from .. import audit

bp = Blueprint("docs", __name__)

# Only these may be shown inline in the browser. Never HTML/SVG (script risk).
INLINE_OK = {"application/pdf", "image/png", "image/jpeg", "image/gif", "text/plain"}
LEVELS = ("view", "download")


@bp.route("/documents")
@login_required
def my_documents():
    owned = (Document.query.options(defer(Document.data))
             .filter_by(owner_id=current_user.id)
             .order_by(Document.id.desc()).all())
    shared = (db.session.query(Document, Grant)
              .options(defer(Document.data))
              .join(Grant, Grant.document_id == Document.id)
              .filter(Grant.user_id == current_user.id)
              .order_by(Document.id.desc()).all())
    return render_template("documents.html", owned=owned, shared=shared)


@bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Choose a file.")
            return render_template("upload.html")
        data = f.read()
        if not data:
            flash("That file is empty.")
            return render_template("upload.html")
        filename = (secure_filename(f.filename) or "file")[:255]
        doc = Document(
            owner_id=current_user.id,        # always the logged-in user, never from the form
            filename=filename,
            content_type=(f.mimetype or "application/octet-stream")[:100],
            data=data,
        )
        db.session.add(doc)
        db.session.flush()                   # gives doc.id
        audit.log("upload", actor=current_user, document_id=doc.id, detail=filename)
        db.session.commit()                  # document + audit row, together
        flash("Uploaded. It is private until you share it.")
        return redirect(url_for("docs.my_documents"))
    return render_template("upload.html")


@bp.route("/documents/<int:doc_id>/view")
@login_required
def view(doc_id):
    doc = authorize(current_user, doc_id, "view")
    audit.log("view", actor=current_user, document_id=doc.id)
    db.session.commit()
    if doc.content_type not in INLINE_OK:
        return render_template("no_preview.html", doc=doc)
    resp = Response(doc.data, mimetype=doc.content_type)
    resp.headers["Content-Disposition"] = f'inline; filename="{doc.filename}"'
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.route("/documents/<int:doc_id>/download")
@login_required
def download(doc_id):
    doc = authorize(current_user, doc_id, "download")
    audit.log("download", actor=current_user, document_id=doc.id)
    db.session.commit()
    resp = send_file(BytesIO(doc.data), mimetype="application/octet-stream",
                     as_attachment=True, download_name=doc.filename)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.route("/documents/<int:doc_id>/manage")
@login_required
def manage(doc_id):
    doc = authorize(current_user, doc_id, "share")
    grants = (db.session.query(Grant, User)
              .join(User, User.id == Grant.user_id)
              .filter(Grant.document_id == doc.id)
              .order_by(User.username).all())
    return render_template("manage.html", doc=doc, grants=grants)


@bp.route("/documents/<int:doc_id>/share", methods=["POST"])
@login_required
def share(doc_id):
    doc = authorize(current_user, doc_id, "share")      # owner or admin only
    back = redirect(url_for("docs.manage", doc_id=doc.id))
    username = request.form.get("username", "").strip().lower()
    level = request.form.get("level", "")
    if level not in LEVELS:
        flash("Choose view or download.")
        return back
    target = User.query.filter_by(username=username).first()
    if target is None:
        flash("No such user.")
        return back
    if target.id == doc.owner_id:
        flash("The owner already has full access.")
        return back
    try:
        existing = Grant.query.filter_by(document_id=doc.id, user_id=target.id).first()
        if existing:
            existing.level = level
        else:
            db.session.add(Grant(document_id=doc.id, user_id=target.id, level=level))
        audit.log("share", actor=current_user, document_id=doc.id,
                  detail=f"{target.username}:{level}")
        db.session.commit()                  # grant + audit row, together
    except IntegrityError:
        db.session.rollback()
        flash("Could not share, please try again.")
        return back
    flash(f"Shared with {target.username} ({level}).")
    return back


@bp.route("/documents/<int:doc_id>/revoke/<int:user_id>", methods=["POST"])
@login_required
def revoke(doc_id, user_id):
    doc = authorize(current_user, doc_id, "revoke")     # owner or admin only
    back = redirect(url_for("docs.manage", doc_id=doc.id))
    grant = Grant.query.filter_by(document_id=doc.id, user_id=user_id).first()
    if grant is None:
        flash("That user has no access.")
        return back
    target = db.session.get(User, user_id)
    db.session.delete(grant)                 # access is gone from this point
    audit.log("revoke", actor=current_user, document_id=doc.id, detail=target.username)
    db.session.commit()                      # removal + audit row, together
    flash(f"Access removed for {target.username}.")
    return back


@bp.route("/documents/<int:doc_id>/delete", methods=["POST"])
@login_required
def delete(doc_id):
    doc = authorize(current_user, doc_id, "delete")     # owner or admin only
    filename = doc.filename
    Grant.query.filter_by(document_id=doc.id).delete()
    db.session.delete(doc)
    audit.log("delete", actor=current_user, document_id=doc_id, detail=filename)
    db.session.commit()                      # audit rows for this document stay
    flash("Document deleted.")
    return redirect(url_for("docs.my_documents"))