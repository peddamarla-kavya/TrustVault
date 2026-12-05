import hashlib
from datetime import datetime, timezone
from sqlalchemy import text
from .extensions import db
from .models import AuditLog

GENESIS = "0" * 64


def _ts(dt):
    if dt.tzinfo is None:                      # SQLite drops the timezone
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")


def compute_hash(prev_hash, actor_id, actor_name, action, document_id, detail, created_at):
    parts = [
        prev_hash,
        str(actor_id),
        actor_name or "",
        action,
        str(document_id),
        detail or "",
        _ts(created_at),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def log(action, actor=None, document_id=None, detail=None, actor_name=None):
    """Add ONE audit row to the current transaction. The caller commits."""
    if db.engine.dialect.name == "postgresql":
        # one writer at a time, so two rows can never share the same prev_hash
        db.session.execute(text("SELECT pg_advisory_xact_lock(7001)"))
    last = db.session.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = last.hash if last else GENESIS
    actor_id = actor.id if actor else None
    name = actor.username if actor else actor_name
    now = datetime.now(timezone.utc)
    row = AuditLog(
        actor_id=actor_id,
        actor_name=name,
        action=action,
        document_id=document_id,
        detail=detail,
        created_at=now,
        prev_hash=prev_hash,
        hash=compute_hash(prev_hash, actor_id, name, action, document_id, detail, now),
    )
    db.session.add(row)
    return row


def verify_chain():
    """Returns (True, None) if intact, else (False, id_of_first_bad_row)."""
    prev = GENESIS
    for row in AuditLog.query.order_by(AuditLog.id):
        expected = compute_hash(prev, row.actor_id, row.actor_name, row.action,
                                row.document_id, row.detail, row.created_at)
        if row.prev_hash != prev or row.hash != expected:
            return False, row.id
        prev = row.hash
    return True, None