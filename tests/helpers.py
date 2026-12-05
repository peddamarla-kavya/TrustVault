from app.extensions import db
from app.models import User, Document, Grant


def make_user(name, admin=False):
    u = User(username=name, is_admin=admin)
    u.set_password("password123")
    db.session.add(u)
    db.session.commit()
    return u


def make_doc(owner):
    d = Document(owner_id=owner.id, filename="a.txt",
                 content_type="text/plain", data=b"secret")
    db.session.add(d)
    db.session.commit()
    return d


def grant(doc, user, level):
    g = Grant(document_id=doc.id, user_id=user.id, level=level)
    db.session.add(g)
    db.session.commit()
    return g