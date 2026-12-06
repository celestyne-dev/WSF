"""Hardening Batch C: the Resource media contract.

An omitted coverMediaId / galleryMediaIds keeps what is stored; an explicit
null cover or an explicit empty gallery clears it. Media still referenced by
a Resource cannot be deleted from the Media Library.
"""
from tests.conftest import auth_headers
from tests.test_resources_cms import _base_payload, manager_token  # noqa: F401


def _media(app, name):
    from app.extensions import db
    from app.models.media import Media

    with app.app_context():
        m = Media(original_filename=name, stored_filename=name, file_path=f"/media/{name}",
                  public_url=f"https://cdn.example.com/{name}", mime_type="image/jpeg")
        db.session.add(m)
        db.session.commit()
        return m.id


def _stored(app, slug):
    from app.models.resource import Resource

    with app.app_context():
        r = Resource.query.filter_by(slug=slug).first()
        return r.cover_media_id, [img.media_id for img in sorted(r.images, key=lambda i: i.position)], r.subtitle


def _put(client, token, slug, payload):
    return client.put(f"/api/v1/resources/{slug}", json=payload, headers=auth_headers(token))


def test_omitted_media_fields_keep_and_explicit_values_clear(client, app, manager_token):  # noqa: F811
    cover, g1, g2 = _media(app, "c.jpg"), _media(app, "g1.jpg"), _media(app, "g2.jpg")
    created = client.post("/api/v1/resources", json=_base_payload(coverMediaId=cover, galleryMediaIds=[g1, g2]),
                          headers=auth_headers(manager_token))
    assert created.status_code == 201
    slug = created.get_json()["data"]["slug"]
    assert _stored(app, slug)[:2] == (cover, [g1, g2])

    # A partial update of another field (no media keys at all) keeps cover and gallery.
    assert _put(client, manager_token, slug, _base_payload(subtitle="New subtitle")).status_code == 200
    assert _stored(app, slug) == (cover, [g1, g2], "New subtitle")

    # Changing only the gallery leaves the cover; changing only the cover leaves the gallery.
    assert _put(client, manager_token, slug, _base_payload(galleryMediaIds=[g2])).status_code == 200
    assert _stored(app, slug)[:2] == (cover, [g2])
    assert _put(client, manager_token, slug, _base_payload(coverMediaId=g1)).status_code == 200
    assert _stored(app, slug)[:2] == (g1, [g2])

    # Explicit null clears the cover only; explicit [] clears the gallery only.
    assert _put(client, manager_token, slug, _base_payload(coverMediaId=None)).status_code == 200
    assert _stored(app, slug)[:2] == (None, [g2])
    assert _put(client, manager_token, slug, _base_payload(galleryMediaIds=[])).status_code == 200
    assert _stored(app, slug)[:2] == (None, [])

    # A gallery id that does not exist is refused and changes nothing.
    assert _put(client, manager_token, slug, _base_payload(galleryMediaIds=[999999])).status_code == 404
    assert _stored(app, slug)[:2] == (None, [])


def test_media_used_by_a_resource_cannot_be_deleted(client, app, manager_token):  # noqa: F811
    from app.extensions import db
    from app.models.user import Role, User

    cover, gal = _media(app, "keep-c.jpg"), _media(app, "keep-g.jpg")
    created = client.post("/api/v1/resources", json=_base_payload(coverMediaId=cover, galleryMediaIds=[gal]),
                          headers=auth_headers(manager_token))
    slug = created.get_json()["data"]["slug"]
    with app.app_context():
        user = User.query.filter_by(email="resources-manager@example.com").first()
        role = Role.query.filter_by(name="super_admin").first() or Role.query.filter_by(name="admin").first()
        user.roles.append(role)
        db.session.commit()
    for mid in (cover, gal):
        resp = client.delete(f"/api/v1/media/{mid}", headers=auth_headers(manager_token))
        assert resp.status_code == 409, resp.get_json()
    # A partial save (no media keys) keeps both references, so they stay protected.
    assert _put(client, manager_token, slug, _base_payload(subtitle="x")).status_code == 200
    assert client.delete(f"/api/v1/media/{cover}", headers=auth_headers(manager_token)).status_code == 409
