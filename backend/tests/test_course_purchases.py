"""Standalone course purchases (registered and purchase-first), on the same
Paystack pipeline as premium Resources. Paystack and email are mocked."""
import threading
import uuid
from unittest.mock import patch

import pytest

from tests.test_guest_checkout import (  # noqa: F401  (fixtures and helpers)
    _access_token, _enable, _init, _member, _payment, _staff, _success, sent,
)
from tests.test_learning_enrollments import _make_program

EMAIL = "learner@example.invalid"


def _product(app, *, price=4900, currency="KES", type_="digital", status="active", sale_price=None):
    from app.extensions import db
    from app.models.commerce import Product

    with app.app_context():
        p = Product(slug=f"course-product-{uuid.uuid4().hex[:6]}", name="Course access", price=price,
                    sale_price=sale_price, currency=currency, type=type_, status=status, is_active=True)
        db.session.add(p)
        db.session.commit()
        return p.id


def _course(app, *, mode="account", **product_kw):
    from app.extensions import db
    from app.models.learning import LearningProgram

    program_id, lessons = _make_program(app, lesson_count=2, access_type="product", product_id=_product(app, **product_kw))
    with app.app_context():
        program = db.session.get(LearningProgram, program_id)
        program.checkout_mode = mode
        db.session.commit()
        return program.slug, program_id


def _guest_buy(client, app, slug, **body):
    payload = {"email": EMAIL, "name": "Lena Learner", "termsAccepted": True, "ageConfirmed": True, **body}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/courses/{slug}", json=payload)
    return res, init


def _confirm_guest(client, app, reference):
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        return client.get(f"/api/v1/checkout/payments/{reference}").get_json()["data"]


def _access(client, program_id, headers):
    from app.models.learning import LearningProgram

    return client.get(f"/api/v1/learning/{LearningProgram.query.get(program_id).slug}", headers=headers) \
        .get_json()["data"]["viewerCanAccess"]


def test_registered_course_checkout_enrols_after_verification(client, app, sent):
    from app.models.learning_enrollment import LearningEnrollment

    _enable(app)
    slug, program_id = _course(app, price=4900, currency="KES")
    headers, uid = _member(client, EMAIL)
    assert _access(client, program_id, headers) is False
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers, json={"amount": 1})
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    assert init.call_args.kwargs["amount_subunits"] == 490000 and init.call_args.kwargs["currency"] == "KES"
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        status = client.get(f"/api/v1/resources/payments/{reference}", headers=headers).get_json()["data"]
    assert status["status"] == "consumed" and status["courseSlug"] == slug
    assert _access(client, program_id, headers) is True
    assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=program_id).count() == 1
    assert "/learning/" in sent[-1][2] and "/purchases/access" not in sent[-1][2]
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        again = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers)
    assert again.status_code == 409 and again.get_json()["error"]["code"] == "already_purchased"


def test_purchase_first_course_activation_needs_the_link_and_the_same_verified_email(client, app, sent):
    from app.models.learning_enrollment import LearningEnrollment

    _enable(app)
    slug, program_id = _course(app, mode="purchase_first")
    res, _ = _guest_buy(client, app, slug)
    assert res.status_code == 201, res.get_json()
    body = _confirm_guest(client, app, res.get_json()["data"]["reference"])
    assert body["state"] == "paid" and body["kind"] == "course"
    assert body["order"]["activationRequired"] is True and body["order"]["downloadAvailable"] is False
    assert "Activate your course" in sent[-1][2]
    token = _access_token(sent)
    # Not signed in: course content stays closed; no session was created.
    assert "refresh" not in res.headers.get("Set-Cookie", "")
    wrong, _ = _member(client, "other@example.invalid")
    assert client.post("/api/v1/purchases/claim", json={"token": token}, headers=wrong).status_code == 403
    headers, uid = _member(client, EMAIL)
    assert _access(client, program_id, headers) is False
    claimed = client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers).get_json()["data"]
    assert len(claimed["claimed"]) == 1
    assert _access(client, program_id, headers) is True
    assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=program_id).count() == 1
    mine = client.get("/api/v1/purchases/mine", headers=headers).get_json()["data"]
    assert mine[0]["kind"] == "course" and mine[0]["courseUrl"] == f"/learning/{slug}"


def test_account_mode_course_refuses_guests_and_ineligible_courses_are_not_sold(client, app):
    _enable(app)
    slug, _ = _course(app, mode="account")
    res, init = _guest_buy(client, app, slug)
    assert res.status_code == 401 and not init.called
    headers, _ = _member(client, EMAIL)
    for kw in ({"type_": "physical"}, {"price": 0}, {"status": "draft"}):
        bad_slug, _ = _course(app, **kw)
        with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init2:
            r = client.post(f"/api/v1/checkout/courses/{bad_slug}", headers=headers)
        assert r.status_code == 422 and not init2.called, kw


def test_currency_and_amount_tampering(client, app, sent):
    _enable(app)
    slug, _ = _course(app, mode="purchase_first", currency="KES")
    res, init = _guest_buy(client, app, slug, currency="USD")
    assert res.status_code == 422 and not init.called
    reference = _guest_buy(client, app, slug)[0].get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction",
               return_value=_success(app, reference, {"amount": 100})):
        body = client.get(f"/api/v1/checkout/payments/{reference}").get_json()["data"]
    assert body["state"] == "review" and "order" not in body


def test_duplicate_webhook_and_concurrent_confirmations_create_one_enrolment(client, app, sent):
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.resource import ResourcePayment, ResourcePurchase
    from app.services.resource_payments import _verify_with_provider_for_webhook, consume_verified_resource_payment

    _enable(app)
    slug, program_id = _course(app)
    headers, uid = _member(client, EMAIL)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        reference = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers).get_json()["data"]["reference"]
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
        assert ResourcePurchase.query.filter_by(learning_program_id=program_id).count() == 1
        assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=program_id).count() == 1


def test_refund_revokes_only_the_purchase_entitlement_and_keeps_progress(client, app, sent, monkeypatch):
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.resource import ResourcePurchase
    from app.services.purchase_delivery import revoke_purchase

    _enable(app)
    slug, program_id = _course(app)
    headers, uid = _member(client, EMAIL)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        reference = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers).get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        client.get(f"/api/v1/resources/payments/{reference}", headers=headers)
    purchase = ResourcePurchase.query.filter_by(learning_program_id=program_id).one()
    revoke_purchase(purchase, status="refunded", reason="Refunded in Paystack", actor=None)
    assert _access(client, program_id, headers) is False
    assert LearningEnrollment.query.filter_by(user_id=uid, learning_program_id=program_id).count() == 1  # kept
    # A learner who ALSO has Lifetime keeps access through Lifetime.
    monkeypatch.setattr("app.services.learning_access.has_lifetime_circle_access", lambda user: True)
    assert _access(client, program_id, headers) is True


def test_lifetime_member_is_not_charged_and_circle_rules_are_unchanged(client, app, monkeypatch):
    _enable(app)
    slug, _ = _course(app)
    headers, _ = _member(client, EMAIL)
    monkeypatch.setattr("app.services.learning_access.has_lifetime_circle_access", lambda user: True)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/courses/{slug}", headers=headers)
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "included_with_membership" and not init.called


def test_studio_checkout_mode_rules_and_course_orders(client, app, sent):
    from app.extensions import db
    from app.models.learning import LearningProgram

    _enable(app)
    slug, program_id = _course(app, mode="purchase_first")
    from app.services.course_purchases import checkout_mode_error

    with app.app_context():
        free_program = LearningProgram(slug="free-course", title="Free", overview=[], status="published",
                                       access_type="free", primary_instructor_id=LearningProgram.query.get(program_id).primary_instructor_id)
        db.session.add(free_program)
        db.session.commit()
        assert checkout_mode_error(free_program, "purchase_first") is not None
        assert checkout_mode_error(LearningProgram.query.get(program_id), "purchase_first") is None
    reference = _guest_buy(client, app, slug)[0].get_json()["data"]["reference"]
    _confirm_guest(client, app, reference)
    staff = _staff(client, app)
    rows = client.get("/api/v1/admin/commerce/purchases?kind=course&activation=pending", headers=staff).get_json()["data"]
    assert [r["reference"] for r in rows] == [reference] and rows[0]["purchase"]["activationPending"] is True
    assert client.get("/api/v1/admin/commerce/purchases?kind=download", headers=staff).get_json()["data"] == []


def test_course_purchase_cannot_be_downloaded(client, app, sent):
    _enable(app)
    slug, _ = _course(app, mode="purchase_first")
    reference = _guest_buy(client, app, slug)[0].get_json()["data"]["reference"]
    _confirm_guest(client, app, reference)
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code == 422


@pytest.mark.parametrize("price,sale,expected", [(4900, None, 490000), (4900, 2900, 290000)])
def test_price_comes_from_the_linked_product(client, app, price, sale, expected):
    _enable(app)
    slug, _ = _course(app, mode="purchase_first", price=price, sale_price=sale)
    _res, init = _guest_buy(client, app, slug)
    assert init.call_args.kwargs["amount_subunits"] == expected
    assert _payment  # helper imported for symmetry with resource tests
