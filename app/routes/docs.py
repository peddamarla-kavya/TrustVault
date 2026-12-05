from io import BytesIO
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_file, Response)
from flask_login import login_required, current_user
from sqlalchemy.orm import defer
from werkzeug.utils import secure_filename
from ..extensions import db
from ..models import Document, Grant
from ..authz import authorize
from .. import audit

bp = Blueprint("docs", __name__)

# Only these may be shown inline in the browser. Never HTML/SVG (script risk).
INLINE_OK = {"application/pdf", "image/png", "image/jpeg", "image/gif", "text/plain"}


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