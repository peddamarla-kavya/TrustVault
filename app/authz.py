from flask import abort
from .extensions import db
from .models import Document, Grant

# What grant level each read action needs
READ_LEVEL = {"view": {"view", "download"}, "download": {"download"}}
OWNER_ONLY = {"share", "revoke", "delete", "audit"}


def authorize(user, doc_id, action):
    """Single gate for every document access. Returns the Document or aborts.

    404 = you may not even know this document exists.
    403 = you can see it, but not do this action.
    """
    if not user.is_authenticated:
        abort(401)

    doc = db.session.get(Document, doc_id)
    if doc is None:
        abort(404)

    if doc.owner_id == user.id:
        return doc

    if action in OWNER_ONLY:
        if user.is_admin:
            return doc
        # someone with a grant may know it exists; a stranger must not
        has_grant = Grant.query.filter_by(document_id=doc.id, user_id=user.id).first()
        abort(403 if has_grant else 404)

    if action not in READ_LEVEL:
        raise ValueError(f"unknown action: {action}")   # fail closed

    grant = Grant.query.filter_by(document_id=doc.id, user_id=user.id).first()
    if grant is None:
        abort(404)
    if grant.level not in READ_LEVEL[action]:
        abort(403)
    return doc