from io import BytesIO
from app.extensions import db
from app.models import Document, Grant, AuditLog
from app.audit import verify_chain
from tests.helpers import make_user, make_doc, grant


def seed(app):
    with app.app_context():
        owner = make_user("owner")
        make_user("eve")
        doc = make_doc(owner)
        bobby = make_user("bobby")
        grant(doc, bobby, "view")
        return doc.id


def login(app, name):
    c = app.test_client()
    r = c.post("/login", data={"username": name, "password": "password123"})
    assert r.status_code == 302
    return c


def test_g1_anonymous_gets_redirected_not_content(web):
    doc_id = seed(web)
    r = web.test_client().get(f"/documents/{doc_id}/view")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert b"secret" not in r.data


def test_g1_stranger_cannot_reach_by_url(web):
    doc_id = seed(web)
    eve = login(web, "eve")
    assert eve.get(f"/documents/{doc_id}/view").status_code == 404
    assert eve.get(f"/documents/{doc_id}/download").status_code == 404
    assert eve.get("/documents/99999/view").status_code == 404   # same as missing


def test_g3_view_only_user_cannot_download_over_http(web):
    doc_id = seed(web)
    bobby = login(web, "bobby")
    r = bobby.get(f"/documents/{doc_id}/view")
    assert r.status_code == 200 and r.data == b"secret"
    assert bobby.get(f"/documents/{doc_id}/download").status_code == 403


def test_g2_access_stops_the_moment_grant_is_removed(web):
    doc_id = seed(web)
    bobby = login(web, "bobby")
    assert bobby.get(f"/documents/{doc_id}/view").status_code == 200
    with web.app_context():
        Grant.query.filter_by(document_id=doc_id).delete()
        db.session.commit()
    assert bobby.get(f"/documents/{doc_id}/view").status_code == 404
    assert bobby.get(f"/documents/{doc_id}/download").status_code == 404


def test_g5_view_and_download_write_exactly_one_audit_row_each(web):
    doc_id = seed(web)
    owner = login(web, "owner")
    assert owner.get(f"/documents/{doc_id}/view").status_code == 200
    assert owner.get(f"/documents/{doc_id}/download").status_code == 200
    with web.app_context():
        assert AuditLog.query.filter_by(action="view", document_id=doc_id).count() == 1
        assert AuditLog.query.filter_by(action="download", document_id=doc_id).count() == 1
        assert verify_chain() == (True, None)


def test_upload_is_private_and_audited(web):
    seed(web)
    owner = login(web, "owner")
    r = owner.post("/upload", data={"file": (BytesIO(b"hello"), "hi.txt")},
                   content_type="multipart/form-data")
    assert r.status_code == 302
    with web.app_context():
        doc_id = Document.query.filter_by(filename="hi.txt").one().id
        assert AuditLog.query.filter_by(action="upload", document_id=doc_id).count() == 1
    assert login(web, "eve").get(f"/documents/{doc_id}/view").status_code == 404
    assert owner.get(f"/documents/{doc_id}/view").status_code == 200