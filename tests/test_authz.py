import pytest
from werkzeug.exceptions import HTTPException
from app.authz import authorize
from app.extensions import db
from tests.helpers import make_user, make_doc, grant

ALL_ACTIONS = ["view", "download", "share", "revoke", "delete"]


def status(user, doc_id, action):
    try:
        authorize(user, doc_id, action)
        return 200
    except HTTPException as e:
        return e.code


def test_owner_can_do_everything(app):
    owner = make_user("owner")
    doc = make_doc(owner)
    for action in ALL_ACTIONS:
        assert status(owner, doc.id, action) == 200


@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_g1_stranger_gets_404(app, action):
    owner, stranger = make_user("owner"), make_user("stranger")
    doc = make_doc(owner)
    assert status(stranger, doc.id, action) == 404


def test_g1_missing_document_is_404(app):
    assert status(make_user("a"), 9999, "view") == 404


def test_g3_view_grant_cannot_download(app):
    owner, bob = make_user("owner"), make_user("bob")
    doc = make_doc(owner)
    grant(doc, bob, "view")
    assert status(bob, doc.id, "view") == 200
    assert status(bob, doc.id, "download") == 403


def test_download_grant_can_view_and_download(app):
    owner, bob = make_user("owner"), make_user("bob")
    doc = make_doc(owner)
    grant(doc, bob, "download")
    assert status(bob, doc.id, "view") == 200
    assert status(bob, doc.id, "download") == 200


@pytest.mark.parametrize("level", ["view", "download"])
@pytest.mark.parametrize("action", ["share", "revoke", "delete"])
def test_g4_grant_holder_cannot_manage(app, level, action):
    owner, bob = make_user("owner"), make_user("bob")
    doc = make_doc(owner)
    grant(doc, bob, level)
    assert status(bob, doc.id, action) == 403


@pytest.mark.parametrize("action", ["share", "revoke", "delete"])
def test_g4_stranger_cannot_manage(app, action):
    owner, eve = make_user("owner"), make_user("eve")
    doc = make_doc(owner)
    assert status(eve, doc.id, action) == 404


def test_admin_manages_but_cannot_read(app):
    owner, admin = make_user("owner"), make_user("admin", admin=True)
    doc = make_doc(owner)
    for action in ["share", "revoke", "delete"]:
        assert status(admin, doc.id, action) == 200
    assert status(admin, doc.id, "view") == 404
    assert status(admin, doc.id, "download") == 404


def test_g2_revoke_is_immediate(app):
    owner, bob = make_user("owner"), make_user("bob")
    doc = make_doc(owner)
    g = grant(doc, bob, "download")
    assert status(bob, doc.id, "download") == 200
    db.session.delete(g)
    db.session.commit()
    assert status(bob, doc.id, "view") == 404
    assert status(bob, doc.id, "download") == 404


def test_unknown_action_fails_closed(app):
    owner, bob = make_user("owner"), make_user("bob")
    doc = make_doc(owner)
    grant(doc, bob, "download")
    with pytest.raises(ValueError):
        authorize(bob, doc.id, "teleport")