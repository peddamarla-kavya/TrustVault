from app.extensions import db
from app.models import Document, Grant, AuditLog, User
from app.audit import verify_chain
from tests.helpers import make_user, make_doc


def seed(app):
    with app.app_context():
        owner = make_user("owner")
        make_user("bob")
        make_user("eve")
        make_user("root", admin=True)
        return make_doc(owner).id


def uid(app, name):
    with app.app_context():
        return User.query.filter_by(username=name).one().id


def login(app, name):
    c = app.test_client()
    r = c.post("/login", data={"username": name, "password": "password123"})
    assert r.status_code == 302
    return c


def share(client, doc_id, username, level):
    return client.post(f"/documents/{doc_id}/share",
                       data={"username": username, "level": level})


def grants_for(app, doc_id):
    with app.app_context():
        return [(g.user_id, g.level) for g in Grant.query.filter_by(document_id=doc_id)]


def test_share_gives_exactly_the_level_granted(web):
    doc_id = seed(web)
    owner, bob = login(web, "owner"), login(web, "bob")
    assert bob.get(f"/documents/{doc_id}/view").status_code == 404   # private first
    assert share(owner, doc_id, "bob", "view").status_code == 302
    r = bob.get(f"/documents/{doc_id}/view")
    assert r.status_code == 200 and r.data == b"secret"
    assert bob.get(f"/documents/{doc_id}/download").status_code == 403


def test_resharing_changes_level_without_duplicate_rows(web):
    doc_id = seed(web)
    owner, bob = login(web, "owner"), login(web, "bob")
    share(owner, doc_id, "bob", "view")
    share(owner, doc_id, "bob", "download")
    assert grants_for(web, doc_id) == [(uid(web, "bob"), "download")]
    assert bob.get(f"/documents/{doc_id}/download").status_code == 200


def test_g2_revoke_over_http_is_immediate(web):
    doc_id = seed(web)
    owner, bob = login(web, "owner"), login(web, "bob")
    share(owner, doc_id, "bob", "download")
    assert bob.get(f"/documents/{doc_id}/view").status_code == 200
    assert bob.get(f"/documents/{doc_id}/download").status_code == 200
    r = owner.post(f"/documents/{doc_id}/revoke/{uid(web, 'bob')}")
    assert r.status_code == 302
    assert bob.get(f"/documents/{doc_id}/view").status_code == 404
    assert bob.get(f"/documents/{doc_id}/download").status_code == 404


def test_g4_non_owner_cannot_share_revoke_delete_or_manage(web):
    doc_id = seed(web)
    owner, bob, eve = login(web, "owner"), login(web, "bob"), login(web, "eve")
    share(owner, doc_id, "bob", "view")
    bob_id = uid(web, "bob")
    for client, expected in ((bob, 403), (eve, 404)):
        assert share(client, doc_id, "eve", "download").status_code == expected
        assert client.post(f"/documents/{doc_id}/revoke/{bob_id}").status_code == expected
        assert client.post(f"/documents/{doc_id}/delete").status_code == expected
        assert client.get(f"/documents/{doc_id}/manage").status_code == expected
    assert grants_for(web, doc_id) == [(bob_id, "view")]      # nothing changed
    with web.app_context():
        assert db.session.get(Document, doc_id) is not None
        assert AuditLog.query.filter_by(action="share").count() == 1
        assert AuditLog.query.filter_by(action="revoke").count() == 0
        assert AuditLog.query.filter_by(action="delete").count() == 0


def test_admin_can_revoke_but_still_cannot_read(web):
    doc_id = seed(web)
    owner, root = login(web, "owner"), login(web, "root")
    share(owner, doc_id, "bob", "view")
    assert root.get(f"/documents/{doc_id}/view").status_code == 404
    r = root.post(f"/documents/{doc_id}/revoke/{uid(web, 'bob')}")
    assert r.status_code == 302
    assert grants_for(web, doc_id) == []


def test_invalid_share_requests_write_nothing(web):
    doc_id = seed(web)
    owner = login(web, "owner")
    share(owner, doc_id, "ghost", "view")            # no such user
    share(owner, doc_id, "bob", "admin")             # not a real level
    share(owner, doc_id, "owner", "view")            # owner sharing with self
    owner.post(f"/documents/{doc_id}/revoke/{uid(web, 'bob')}")   # bob has no grant
    assert grants_for(web, doc_id) == []
    with web.app_context():
        assert AuditLog.query.filter(AuditLog.action.in_(["share", "revoke"])).count() == 0


def test_g5_share_and_revoke_write_exactly_one_audit_row_each(web):
    doc_id = seed(web)
    owner = login(web, "owner")
    share(owner, doc_id, "bob", "view")
    owner.post(f"/documents/{doc_id}/revoke/{uid(web, 'bob')}")
    with web.app_context():
        rows = AuditLog.query.filter_by(document_id=doc_id).order_by(AuditLog.id).all()
        assert [(r.action, r.detail) for r in rows] == [("share", "bob:view"),
                                                         ("revoke", "bob")]
        assert verify_chain() == (True, None)


def test_delete_removes_document_and_grants_but_audit_survives(web):
    doc_id = seed(web)
    owner, bob = login(web, "owner"), login(web, "bob")
    share(owner, doc_id, "bob", "download")
    assert owner.post(f"/documents/{doc_id}/delete").status_code == 302
    assert bob.get(f"/documents/{doc_id}/view").status_code == 404
    assert grants_for(web, doc_id) == []
    with web.app_context():
        assert db.session.get(Document, doc_id) is None
        assert AuditLog.query.filter_by(action="share", document_id=doc_id).count() == 1
        assert AuditLog.query.filter_by(action="delete", document_id=doc_id).count() == 1
        assert verify_chain() == (True, None)