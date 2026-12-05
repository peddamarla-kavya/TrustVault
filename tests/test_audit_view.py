from tests.helpers import make_user, make_doc


def seed(app):
    with app.app_context():
        owner = make_user("owner")
        make_user("bob")
        make_user("eve")
        make_user("root", admin=True)
        return make_doc(owner).id


def login(app, name):
    c = app.test_client()
    r = c.post("/login", data={"username": name, "password": "password123"})
    assert r.status_code == 302
    return c


def setup_trail(web):
    doc_id = seed(web)
    owner, bob = login(web, "owner"), login(web, "bob")
    owner.post(f"/documents/{doc_id}/share", data={"username": "bob", "level": "view"})
    bob.get(f"/documents/{doc_id}/view")
    return doc_id, owner


def test_owner_reads_the_trail_of_their_document(web):
    doc_id, owner = setup_trail(web)
    r = owner.get(f"/documents/{doc_id}/audit")
    assert r.status_code == 200
    assert b"bob:view" in r.data            # the share entry
    assert b"bob" in r.data                 # bob's view entry


def test_only_owner_or_admin_can_read_a_document_trail(web):
    doc_id, _ = setup_trail(web)
    assert web.test_client().get(f"/documents/{doc_id}/audit").status_code == 302
    assert login(web, "bob").get(f"/documents/{doc_id}/audit").status_code == 403
    assert login(web, "eve").get(f"/documents/{doc_id}/audit").status_code == 404
    assert login(web, "root").get(f"/documents/{doc_id}/audit").status_code == 200


def test_global_trail_is_scoped_to_the_viewer(web):
    _, owner = setup_trail(web)
    assert b"bob:view" in owner.get("/audit").data
    r = login(web, "eve").get("/audit")
    assert r.status_code == 200
    assert b"bob:view" not in r.data
    assert b"Hash chain" not in r.data      # chain status is admin-only


def test_admin_sees_everything_and_chain_status(web):
    setup_trail(web)
    r = login(web, "root").get("/audit")
    assert r.status_code == 200
    assert b"bob:view" in r.data
    assert b"Hash chain: intact" in r.data


def test_no_http_way_to_edit_or_delete_audit_rows(web):
    doc_id, owner = setup_trail(web)
    for url in ("/audit", f"/documents/{doc_id}/audit"):
        for method in ("post", "put", "patch", "delete"):
            assert getattr(owner, method)(url).status_code == 405
    assert owner.get("/audit/1").status_code == 404