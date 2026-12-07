"""Batch D4: course bundles through the existing Shop + Paystack pipeline.

Paystack and email are mocked. All products, programmes and people are
fictional ("Fictional ..." / example.invalid)."""
import threading
import uuid
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import make_org, register
from tests.test_guest_checkout import _access_token, _enable, _init, _success, sent  # noqa: F401
from tests.test_course_purchases import _member, _product
from tests.test_learning_enrollments import _make_program

EMAIL = "bundle-learner@example.invalid"
PRODUCTS = "/api/v1/products"
CHECKOUT = "/api/v1/checkout/bundles"
ADMIN = "/api/v1/admin/commerce/purchases"


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


def _program(app, title="Fictional Course", **kw):
    pid, lessons = _make_program(app, lesson_count=2, access_type="product", title=title,
                                 product_id=_product(app), **kw)
    return pid


def _bundle_product(app, slug=None):
    from app.extensions import db
    from app.models.commerce import Product

    p = Product(slug=slug or f"fictional-bundle-{uuid.uuid4().hex[:6]}", name="Fictional Leadership Bundle",
                price=0, currency="KES", type="digital", status="active", is_active=True, description=[])
    db.session.add(p)
    db.session.commit()
    return p.slug


def _configure(client, admin, slug, program_ids, prices=None, **extra):
    body = {"programIds": program_ids, "prices": prices if prices is not None else {"KES": 900000, "USD": 6900}, **extra}
    return client.put(f"{PRODUCTS}/{slug}/bundle", json=body, headers=admin["headers"])


def _switch(on=True):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    save_activation({"bundles": on})
    db.session.commit()


def _on_sale(client, app, admin, n=2, **extra):
    _switch(True)
    ids = [_program(app, title=f"Fictional Course {i}") for i in range(n)]
    slug = _bundle_product(app)
    r = _configure(client, admin, slug, ids, **extra)
    assert r.status_code == 200, r.get_json()
    from app.extensions import db
    from app.models.commerce import Product

    product = Product.query.filter_by(slug=slug).one()
    product.purchase_destination = "bundle"
    db.session.commit()
    return slug, ids


def _buy(client, app, slug, headers, **body):
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{CHECKOUT}/{slug}", json=body, headers=headers)
    return res, init


def _confirm(client, app, reference, headers):
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        return client.get(f"/api/v1/resources/payments/{reference}", headers=headers).get_json()["data"]


def _can_open(client, program_id, headers):
    from app.models.learning import LearningProgram

    return client.get(f"/api/v1/learning/{LearningProgram.query.get(program_id).slug}", headers=headers) \
        .get_json()["data"]["viewerCanAccess"]


def _purchase(reference):
    from app.extensions import db
    from app.models.resource import ResourcePayment, ResourcePurchase

    db.session.expire_all()
    payment = ResourcePayment.query.filter_by(reference=reference).one()
    return db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None


# --- administration and eligibility (D4.2 / D4.3) ------------------------------------------------

def test_bundle_configuration_validation(client, app, admin):
    a, b = _program(app), _program(app)
    slug = _bundle_product(app)
    # Duplicates refused.
    r = _configure(client, admin, slug, [a, a, b])
    assert r.status_code == 422 and "only once" in r.get_json()["error"]["message"]
    # One programme isn't a bundle.
    assert _configure(client, admin, slug, [a]).status_code == 422
    # Prices: KES/USD only, positive integers in minor units.
    for bad in ({"EUR": 100}, {"KES": 0}, {"KES": 10.5}, {"KES": -1}, {}):
        assert _configure(client, admin, slug, [a, b], prices=bad).status_code == 422, bad
    # Free / circle-only / external programmes can't be bundled.
    free = _make_program(app, lesson_count=1, access_type="free")[0]
    r = _configure(client, admin, slug, [a, free])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "program_not_eligible"
    # Valid.
    r = _configure(client, admin, slug, [b, a], accessTerms="Fictional lifetime access to each course.",
                   disclosures="Fictional disclosure.", checkoutMode="purchase_first")
    assert r.status_code == 200, r.get_json()
    data = r.get_json()["data"]
    assert [p["id"] for p in data["programs"]] == [b, a] and data["prices"] == {"KES": 900000, "USD": 6900}
    # Non-staff can't configure.
    learner, _ = _member(client, EMAIL)
    assert client.put(f"{PRODUCTS}/{slug}/bundle", json={"programIds": [a, b], "prices": {"KES": 1}},
                      headers=learner).status_code == 403
    # The destination needs a configured bundle.
    empty = _bundle_product(app)
    r = client.get(f"{PRODUCTS}/{empty}/bundle", headers=admin["headers"])
    assert r.get_json()["data"]["configured"] is False


def test_partner_programmes_are_excluded(client, app, admin):
    org = make_org(app)
    partner_prog = _program(app, provider_organization_id=org)
    wsf = _program(app)
    r = _configure(client, admin, _bundle_product(app), [wsf, partner_prog])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "partner_bundle_disabled"


# --- purchase and access (D4.4) -----------------------------------------------------------------

def test_account_purchase_grants_every_programme_in_kes_and_usd(client, app, admin, sent):
    from app.models.learning_enrollment import LearningEnrollment

    _enable(app)
    slug, ids = _on_sale(client, app, admin, n=3)
    page = client.get(f"{PRODUCTS}/{slug}").get_json()["data"]["purchase"]
    assert page["destination"] == "bundle" and len(page["programs"]) == 3
    assert {p["currency"] for p in page["prices"]} == {"KES", "USD"}
    headers, uid = _member(client, EMAIL)
    # Currency must be chosen when there are two; tampered amounts are ignored.
    res, init = _buy(client, app, slug, headers)
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "currency_required" and not init.called
    res, init = _buy(client, app, slug, headers, currency="USD", amount=1, amountMinor=1)
    assert res.status_code == 201, res.get_json()
    assert init.call_args.kwargs["amount_subunits"] == 6900 and init.call_args.kwargs["currency"] == "USD"
    reference = res.get_json()["data"]["reference"]
    assert not any(_can_open(client, pid, headers) for pid in ids)
    status = _confirm(client, app, reference, headers)
    assert status["status"] == "consumed" and status["bundleSlug"] == slug
    assert all(_can_open(client, pid, headers) for pid in ids)
    for pid in ids:
        assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=pid).count() == 1
    assert "Courses included:" in sent[-1][2] and "Fictional Course 2" in sent[-1][2]
    mine = client.get("/api/v1/purchases/mine", headers=headers).get_json()["data"]
    assert mine[0]["kind"] == "bundle" and len(mine[0]["programs"]) == 3
    assert all(p["courseUrl"] for p in mine[0]["programs"])
    # The same bundle can't be bought twice; one of its courses can't be bought on its own either.
    again, _ = _buy(client, app, slug, headers, currency="KES")
    assert again.status_code == 409 and again.get_json()["error"]["code"] == "already_purchased"
    from app.models.learning import LearningProgram

    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        direct = client.post(f"/api/v1/checkout/courses/{LearningProgram.query.get(ids[0]).slug}", headers=headers)
    assert direct.status_code == 409 and direct.get_json()["error"]["code"] == "already_purchased"


def test_guest_bundle_purchase_and_activation(client, app, admin, sent):
    _enable(app)
    slug, ids = _on_sale(client, app, admin, checkoutMode="purchase_first", prices={"KES": 500000})
    payload = {"email": EMAIL, "name": "Fictional Guest", "termsAccepted": True, "ageConfirmed": True}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        res = client.post(f"{CHECKOUT}/{slug}", json=payload)
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        body = client.get(f"/api/v1/checkout/payments/{reference}").get_json()["data"]
    assert body["state"] == "paid" and body["kind"] == "bundle" and body["order"]["activationRequired"] is True
    assert body["order"]["downloadAvailable"] is False and len(body["programs"]) == 2
    token = _access_token(sent)
    headers, uid = _member(client, EMAIL)
    assert not _can_open(client, ids[0], headers)
    claimed = client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers).get_json()["data"]
    assert len(claimed["claimed"]) == 1
    assert all(_can_open(client, pid, headers) for pid in ids)
    # Recovery: a new access link can be requested for the purchase email.
    with patch("app.services.purchase_delivery.send_email", return_value=True):
        assert client.post("/api/v1/purchases/recover", json={"email": EMAIL}).status_code in (200, 202)


def test_account_mode_bundle_refuses_guests(client, app, admin):
    _enable(app)
    slug, _ = _on_sale(client, app, admin)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{CHECKOUT}/{slug}", json={"email": EMAIL, "termsAccepted": True, "ageConfirmed": True,
                                                      "currency": "KES"})
    assert res.status_code == 401 and not init.called


def test_duplicate_webhook_and_concurrent_confirmation_grant_once(client, app, admin, sent):
    from app.models.bundles import BundleGrant
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.resource import ResourcePayment, ResourcePurchase
    from app.services.resource_payments import _verify_with_provider_for_webhook, consume_verified_resource_payment

    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, uid = _member(client, EMAIL)
    reference = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    with app.app_context(), patch("app.services.resource_payments.verify_transaction",
                                  return_value=_success(app, reference)):
        _verify_with_provider_for_webhook(ResourcePayment.query.filter_by(reference=reference).one())
    barrier, outcomes = threading.Barrier(4), []

    def consume():
        with app.app_context():
            barrier.wait()
            outcomes.append(consume_verified_resource_payment(reference)["outcome"])
    threads = [threading.Thread(target=consume) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(outcomes) == ["already_consumed"] * 3 + ["consumed"]
    with app.app_context():
        purchase = ResourcePurchase.query.filter_by(course_bundle_id=ResourcePayment.query.filter_by(
            reference=reference).one().course_bundle_id).one()
        assert BundleGrant.query.filter_by(purchase_id=purchase.id).count() == 2
        for pid in ids:
            assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=pid).count() == 1
    # A replayed webhook later changes nothing.
    assert consume_verified_resource_payment(reference)["outcome"] == "already_consumed"


def test_bundle_changed_after_checkout_started_keeps_the_snapshot(client, app, admin, sent):
    from app.models.bundles import BundleGrant

    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    reference = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    # Staff swap a course and change the price while the buyer is paying.
    newer = _program(app, title="Fictional Added Later")
    assert _configure(client, admin, slug, [ids[0], newer], prices={"KES": 1}).status_code == 200
    _confirm(client, app, reference, headers)
    purchase = _purchase(reference)
    granted = sorted(g.learning_program_id for g in BundleGrant.query.filter_by(purchase_id=purchase.id))
    assert granted == sorted(ids)  # what was on sale when checkout started
    assert _can_open(client, ids[1], headers) and not _can_open(client, newer, headers)
    # Grants are immutable at the database level.
    from app.extensions import db

    grant = BundleGrant.query.filter_by(purchase_id=purchase.id).first()
    grant.learning_program_id = newer
    with pytest.raises(Exception):
        db.session.commit()
    db.session.rollback()


def test_historical_purchases_survive_later_edits(client, app, admin, sent):
    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    reference = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    _confirm(client, app, reference, headers)
    other = _program(app, title="Fictional Replacement")
    assert _configure(client, admin, slug, [other, _program(app)]).status_code == 200
    assert all(_can_open(client, pid, headers) for pid in ids)  # existing buyer keeps both
    assert not _can_open(client, other, headers)  # and gets nothing silently added
    # The product can't be deleted any more; archive instead.
    r = client.delete(f"{PRODUCTS}/{slug}", headers=admin["headers"])
    assert r.status_code == 409


# --- overlap with other access sources ------------------------------------------------------------

def test_existing_direct_ownership_needs_confirmation_and_all_owned_is_refused(client, app, admin, sent):
    from app.models.learning import LearningProgram

    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    # Buy the first course on its own.
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        ref = client.post(f"/api/v1/checkout/courses/{LearningProgram.query.get(ids[0]).slug}",
                          headers=headers).get_json()["data"]["reference"]
    _confirm(client, app, ref, headers)
    page = client.get(f"{PRODUCTS}/{slug}", headers=headers).get_json()["data"]["purchase"]
    assert [p["viewerHasAccess"] for p in page["programs"]] == [True, False]
    res, init = _buy(client, app, slug, headers, currency="KES")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "owned_programs_included" and not init.called
    assert res.get_json()["error"]["details"]["owned"][0]["id"] == ids[0]
    res, init = _buy(client, app, slug, headers, currency="KES", acknowledgeOwned=True)
    assert res.status_code == 201 and init.call_args.kwargs["amount_subunits"] == 900000  # no proration
    # A learner who already has every course can't buy it.
    other, _ = _member(client, "owner-all@example.invalid")
    with patch("app.services.learning_access.has_lifetime_circle_access", return_value=True), \
            patch("app.services.learning_access.lifetime_unlocks_program", return_value=True):
        res, init = _buy(client, app, slug, other, currency="KES")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "already_owns_all" and not init.called


def test_overlapping_bundles_and_independent_refunds(client, app, admin, sent):
    from app.models.learning_enrollment import LearningEnrollment
    from app.services.purchase_delivery import revoke_purchase

    _enable(app)
    _switch(True)
    shared = _program(app, title="Fictional Shared Course")
    only_a, only_b = _program(app, title="Fictional A"), _program(app, title="Fictional B")
    slug_a, slug_b = _bundle_product(app), _bundle_product(app)
    for slug, ids in ((slug_a, [shared, only_a]), (slug_b, [shared, only_b])):
        assert _configure(client, admin, slug, ids, prices={"KES": 100000}).status_code == 200
        from app.extensions import db
        from app.models.commerce import Product

        Product.query.filter_by(slug=slug).one().purchase_destination = "bundle"
        db.session.commit()
    headers, uid = _member(client, EMAIL)
    ref_a = _buy(client, app, slug_a, headers)[0].get_json()["data"]["reference"]
    _confirm(client, app, ref_a, headers)
    res, _ = _buy(client, app, slug_b, headers, acknowledgeOwned=True)
    assert res.status_code == 201, res.get_json()
    _confirm(client, app, res.get_json()["data"]["reference"], headers)
    # Refund bundle A in full: only what ONLY A granted goes.
    revoke_purchase(_purchase(ref_a), status="refunded", reason="Fictional refund", actor=None)
    assert _can_open(client, shared, headers)  # still granted by B
    assert not _can_open(client, only_a, headers)
    assert _can_open(client, only_b, headers)
    # History kept: the enrolment row stays.
    assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=only_a).count() == 1
    # A duplicate refund changes nothing.
    _, changed = revoke_purchase(_purchase(ref_a), status="refunded", reason="again", actor=None)
    assert changed is False


def test_lifetime_and_circle_access_are_preserved(client, app, admin, sent, monkeypatch):
    from app.services.purchase_delivery import revoke_purchase

    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    ref = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    _confirm(client, app, ref, headers)
    revoke_purchase(_purchase(ref), status="refunded", reason="Fictional", actor=None)
    assert not _can_open(client, ids[0], headers)
    monkeypatch.setattr("app.services.learning_access.has_lifetime_circle_access", lambda user: True)
    assert _can_open(client, ids[0], headers)  # Lifetime is its own source


# --- partial refunds (D4.6) ----------------------------------------------------------------------

def test_partial_refund_is_recorded_without_changing_access(client, app, admin, sent):
    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    ref = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    _confirm(client, app, ref, headers)
    url = f"{ADMIN}/{ref}/partial-refund"
    body = {"amountMinor": 100000, "reason": "Fictional goodwill", "idempotencyKey": "fict-rf-1"}
    r = client.post(url, json=body, headers=admin["headers"])
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["data"]["purchase"]["partialRefunds"][0]["amount"] == 100000
    # Same key again: no second record.
    r = client.post(url, json=body, headers=admin["headers"])
    assert r.status_code == 200 and len(r.get_json()["data"]["purchase"]["partialRefunds"]) == 1
    # Can't reach or exceed the amount paid (that is a full refund).
    r = client.post(url, json={**body, "idempotencyKey": "fict-rf-2", "amountMinor": 800000},
                    headers=admin["headers"])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "refund_exceeds_payment"
    for bad in ({"amountMinor": 0}, {"amountMinor": 1.5}, {"reason": ""}, {"idempotencyKey": ""}):
        assert client.post(url, json={**body, "idempotencyKey": "fict-x", **bad},
                           headers=admin["headers"]).status_code == 422, bad
    assert all(_can_open(client, pid, headers) for pid in ids)  # access unchanged
    # Learners can't record refunds.
    assert client.post(url, json={**body, "idempotencyKey": "fict-rf-3"}, headers=headers).status_code in (401, 403)
    # Append-only.
    from app.extensions import db
    from app.models.bundles import PurchasePartialRefund

    row = PurchasePartialRefund.query.first()
    row.amount_minor = 1
    with pytest.raises(Exception):
        db.session.commit()
    db.session.rollback()


def test_concurrent_partial_refunds_never_exceed_the_payment(client, app, admin, sent):
    from app.models.bundles import PurchasePartialRefund
    from app.services.course_bundles import record_partial_refund

    _enable(app)
    slug, _ = _on_sale(client, app, admin)
    headers, _ = _member(client, EMAIL)
    ref = _buy(client, app, slug, headers, currency="KES")[0].get_json()["data"]["reference"]
    _confirm(client, app, ref, headers)
    purchase_id = _purchase(ref).id
    barrier, results = threading.Barrier(3), []

    def refund(i):
        from app.extensions import db
        from app.models.resource import ResourcePurchase

        with app.app_context():
            barrier.wait()
            try:
                record_partial_refund(db.session.get(ResourcePurchase, purchase_id), amount_minor=400000,
                                      reason="Fictional", idempotency_key=f"fict-c-{i}", provider_reference=None,
                                      actor=None)
                results.append("ok")
            except Exception as exc:  # noqa: BLE001
                results.append(getattr(exc, "code", "error"))
    threads = [threading.Thread(target=refund, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert results.count("ok") == 2 and results.count("refund_exceeds_payment") == 1, results
    total = sum(r.amount_minor for r in PurchasePartialRefund.query.filter_by(purchase_id=purchase_id))
    assert total == 800000 < 900000


# --- regression: single-course checkout unchanged ----------------------------------------------

def test_single_course_checkout_is_unchanged(client, app, sent):
    from tests.test_course_purchases import _course

    _enable(app)
    slug, program_id = _course(app, price=4900, currency="KES")
    headers, _ = _member(client, EMAIL)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers)
    assert res.status_code == 201 and init.call_args.kwargs["amount_subunits"] == 490000
    status = _confirm(client, app, res.get_json()["data"]["reference"], headers)
    assert status["courseSlug"] == slug and status["bundleSlug"] is None
    assert _can_open(client, program_id, headers)


def test_bundle_checkout_is_off_until_activated_and_started_payments_still_complete(client, app, admin):
    """Activation flag 'bundles' (off on deploy): no shop listing, no checkout;
    a payment started while it was on still grants after it is switched off."""
    _enable(app)
    slug, ids = _on_sale(client, app, admin)
    headers, _ = _member(client, "bundle-switch@example.invalid")
    res, _ = _buy(client, app, slug, headers, currency="KES")
    assert res.status_code in (200, 201), res.get_json()
    reference = res.get_json()["data"]["reference"]
    _switch(False)
    data = client.get(f"{PRODUCTS}/{slug}").get_json()["data"]
    assert (data.get("purchase") or {}).get("destination") != "bundle"
    admin_view = client.get(f"{PRODUCTS}/{slug}/bundle", headers=admin["headers"]).get_json()["data"]
    assert "switched off" in admin_view["onSaleProblem"]
    other, _ = _member(client, "bundle-switch-2@example.invalid")
    refused, init = _buy(client, app, slug, other, currency="KES")
    assert refused.status_code >= 400 and not init.called
    _confirm(client, app, reference, headers)
    assert all(_can_open(client, pid, headers) for pid in ids)
