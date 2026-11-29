"""Shop products -> CMS-managed purchase destination (internal resource or
course checkout, external URL, or not sold online)."""
import uuid
from datetime import date

import pytest

from tests.test_course_purchases import _course
from tests.test_guest_checkout import _enable, _staff


@pytest.fixture()
def protected_root(app, tmp_path):
    app.config["PROTECTED_MEDIA_ROOT"] = str(tmp_path)
    return tmp_path


def _premium(app, root, access_type="premium"):
    from app.extensions import db
    from app.models.resource import Resource
    from tests.pricing_helpers import seed_legacy_price

    (root / "kit.pdf").write_bytes(b"%PDF-1.4 kit")
    with app.app_context():
        r = Resource(slug=f"kit-{uuid.uuid4().hex[:6]}", name="Kit", access_type=access_type, checkout_mode="guest"
                     if access_type == "premium" else "account", protected_file_path="kit.pdf", status="published",
                     published_date=date.today(), description=[], price=1500, currency="KES")
        seed_legacy_price(r)
        db.session.add(r)
        db.session.commit()
        return r.slug


def _payload(**kw):
    return {"name": kw.pop("name", "Shop item"), "type": "digital", "price": 999, "currency": "KES",
            "status": "active", "description": [], **kw}


def test_existing_external_links_and_informational_products_are_unchanged(client, app):
    h = _staff(client, app, "products_manager")
    ext = client.post("/api/v1/products", headers=h, json=_payload(purchaseUrl="https://shop.example.com/x")).get_json()["data"]
    info = client.post("/api/v1/products", headers=h, json=_payload(name="Info only")).get_json()["data"]
    assert ext["purchase_destination"] == "external" and info["purchase_destination"] == "none"
    pub = client.get(f"/api/v1/products/{ext['slug']}").get_json()["data"]
    assert pub["purchase"] == {"destination": "external", "url": "https://shop.example.com/x"}
    assert client.get(f"/api/v1/products/{info['slug']}").get_json()["data"]["purchase"] == {"destination": "none"}


def test_internal_resource_checkout_uses_the_resource_price(client, app, protected_root):
    _enable(app)
    h = _staff(client, app, "products_manager")
    slug = _premium(app, protected_root)
    created = client.post("/api/v1/products", headers=h,
                          json=_payload(resourceSlug=slug, purchaseDestination="resource", price=1)).get_json()["data"]
    assert any("linked Resource's prices" in n for n in created["studioAdvisories"])
    pub = client.get(f"/api/v1/products/{created['slug']}").get_json()["data"]["purchase"]
    assert pub["destination"] == "resource" and pub["targetSlug"] == slug and pub["guestCheckout"] is True
    assert pub["prices"][0]["amountMinor"] == 150000  # the Resource's price, not the product's 1


def test_incompatible_destinations_are_refused(client, app, protected_root):
    h = _staff(client, app, "products_manager")
    members_only = _premium(app, protected_root, access_type="member_only")
    bad = client.post("/api/v1/products", headers=h,
                      json=_payload(resourceSlug=members_only, purchaseDestination="resource"))
    assert bad.status_code == 422 and "purchaseDestination" in bad.get_json()["error"]["details"]
    assert client.post("/api/v1/products", headers=h, json=_payload(purchaseDestination="external")).status_code == 422
    assert client.post("/api/v1/products", headers=h, json=_payload(purchaseDestination="course")).status_code == 422


def test_internal_course_checkout_through_the_linked_course(client, app):
    from app.extensions import db
    from app.models.commerce import Product
    from app.models.learning import LearningProgram

    _enable(app)
    course_slug, program_id = _course(app, mode="purchase_first", price=4900)
    h = _staff(client, app, "products_manager")
    with app.app_context():
        product_slug = db.session.get(Product, db.session.get(LearningProgram, program_id).product_id).slug
    payload = client.get(f"/api/v1/products/{product_slug}", headers=h).get_json()["data"]
    assert any("course is linked" in n for n in payload["studioAdvisories"])
    res = client.put(f"/api/v1/products/{product_slug}", headers=h,
                     json=_payload(name="Course access", price=4900, purchaseDestination="course"))
    assert res.status_code == 200, res.get_json()
    pub = client.get(f"/api/v1/products/{product_slug}").get_json()["data"]["purchase"]
    assert pub["destination"] == "course" and pub["targetSlug"] == course_slug and pub["amountMinor"] == 490000
