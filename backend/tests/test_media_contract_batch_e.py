"""Hardening Batch E: the media contract beyond Resources.

An omitted cover/logo/photo/gallery field keeps what is stored; an explicit
null (or an explicit empty gallery) clears it; an unknown gallery id is
refused. All records here are FICTIONAL test data.
"""
from tests.conftest import auth_headers
from tests.test_products_cms import _base_payload, manager_token  # noqa: F401
from tests.test_resource_media_contract_batch_c import _media


def _stored(app, slug):
    from app.models.commerce import Product

    with app.app_context():
        p = Product.query.filter_by(slug=slug).first()
        return p.cover_media_id, [img.media_id for img in sorted(p.images, key=lambda i: i.position)]


def _payload(**overrides):
    payload = _base_payload(**overrides)
    for key in ("coverMediaId", "galleryMediaIds"):
        if key not in overrides:
            payload.pop(key, None)
    return payload


def test_product_omitted_media_keeps_and_explicit_values_clear(client, app, manager_token):  # noqa: F811
    cover, g1, g2 = _media(app, "e-c.jpg"), _media(app, "e-g1.jpg"), _media(app, "e-g2.jpg")
    created = client.post("/api/v1/products", json=_payload(coverMediaId=cover, galleryMediaIds=[g1, g2]),
                          headers=auth_headers(manager_token))
    assert created.status_code == 201, created.get_json()
    slug = created.get_json()["data"]["slug"]

    def put(**kw):
        return client.put(f"/api/v1/products/{slug}", json=_payload(**kw), headers=auth_headers(manager_token))

    assert put(name="Fictional renamed product").status_code == 200
    assert _stored(app, slug) == (cover, [g1, g2])
    assert put(galleryMediaIds=[g2]).status_code == 200
    assert _stored(app, slug) == (cover, [g2])
    assert put(coverMediaId=None).status_code == 200
    assert _stored(app, slug) == (None, [g2])
    assert put(galleryMediaIds=[]).status_code == 200
    assert _stored(app, slug) == (None, [])
    assert put(galleryMediaIds=[999999]).status_code == 404
    assert _stored(app, slug) == (None, [])


def test_organization_and_person_omitted_media_keep_and_null_clears(client, app):
    from app.models.people import Organization, Person
    from tests.test_career_outcomes_and_workplace import _org_admin

    headers = _org_admin(client, app)
    logo, photo = _media(app, "e-logo.jpg"), _media(app, "e-photo.jpg")

    org = client.post("/api/v1/organizations", json={"name": "Fictional Org", "logoMediaId": logo}, headers=headers)
    assert org.status_code == 201, org.get_json()
    org_slug = org.get_json()["data"]["slug"]
    person = client.post("/api/v1/people", json={"name": "Fictional Person", "photoMediaId": photo}, headers=headers)
    assert person.status_code == 201, person.get_json()
    person_slug = person.get_json()["data"]["slug"]

    def stored():
        with app.app_context():
            return (Organization.query.filter_by(slug=org_slug).one().logo_media_id,
                    Person.query.filter_by(slug=person_slug).one().photo_media_id)

    assert client.put(f"/api/v1/organizations/{org_slug}", json={"name": "Fictional Org 2"}, headers=headers).status_code == 200
    assert client.put(f"/api/v1/people/{person_slug}", json={"name": "Fictional Person 2"}, headers=headers).status_code == 200
    assert stored() == (logo, photo)
    assert client.put(f"/api/v1/organizations/{org_slug}", json={"name": "Fictional Org", "logoMediaId": None}, headers=headers).status_code == 200
    assert client.put(f"/api/v1/people/{person_slug}", json={"name": "Fictional Person", "photoMediaId": None}, headers=headers).status_code == 200
    assert stored() == (None, None)
