from flask import Blueprint, render_template
from flask_login import login_required, current_user
from sqlalchemy import or_, select
from ..models import AuditLog, Document
from ..authz import authorize
from .. import audit

bp = Blueprint("auditlog", __name__)
LIMIT = 200


@bp.route("/audit")
@login_required
def my_audit():
    q = AuditLog.query
    if not current_user.is_admin:
        owned_ids = select(Document.id).where(Document.owner_id == current_user.id)
        q = q.filter(or_(AuditLog.document_id.in_(owned_ids),
                         AuditLog.actor_id == current_user.id))
    rows = q.order_by(AuditLog.id.desc()).limit(LIMIT).all()
    intact = audit.verify_chain() if current_user.is_admin else None
    return render_template("audit.html", rows=rows, title="Audit trail", intact=intact)


@bp.route("/documents/<int:doc_id>/audit")
@login_required
def document_audit(doc_id):
    doc = authorize(current_user, doc_id, "audit")      # owner or admin only
    rows = (AuditLog.query.filter_by(document_id=doc.id)
            .order_by(AuditLog.id.desc()).limit(LIMIT).all())
    return render_template("audit.html", rows=rows,
                           title=f"Audit trail: {doc.filename}", intact=None)