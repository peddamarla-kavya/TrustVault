import os
import pytest
from flask_migrate import upgrade, downgrade
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from app import create_app, audit
from app.extensions import db
from app.models import AuditLog

PG = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not PG, reason="set TEST_DATABASE_URL to a Postgres database ending in _test")


@pytest.fixture
def pg_app():
    if not PG.rsplit("/", 1)[-1].endswith("_test"):
        raise RuntimeError("refusing to run: not a *_test database")
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": PG,
                      "WTF_CSRF_ENABLED": False})
    with app.app_context():
        downgrade(revision="base")      # start clean
        upgrade()                       # the REAL migrations, triggers included
    yield app
    with app.app_context():
        db.session.remove()
        downgrade(revision="base")


def test_g5_database_itself_refuses_update_delete_truncate(pg_app):
    with pg_app.app_context():
        audit.log("signup", actor_name="someone")
        db.session.commit()
        for sql in ("UPDATE audit_log SET action = 'hacked'",
                    "DELETE FROM audit_log",
                    "TRUNCATE audit_log"):
            with pytest.raises(DBAPIError) as err:
                db.session.execute(text(sql))
            assert "append-only" in str(err.value)
            db.session.rollback()
        assert AuditLog.query.count() == 1
        assert AuditLog.query.one().action == "signup"
        assert audit.verify_chain() == (True, None)