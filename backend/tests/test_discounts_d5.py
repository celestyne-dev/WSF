"""Batch D5: discount codes on the one ResourcePayment checkout.
Paystack and email are mocked; every code, person and course is fictional."""
import threading
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import register
from tests.test_course_bundles_d4 import _on_sale, _switch
from tests.test_course_purchases import _course
from tests.test_guest_checkout import _enable, _init, _member, _success, sent  # noqa: F401

ADMIN = "/api/v1/admin/commerce/discounts"
COURSES = "/api/v1/checkout/courses"
BUNDLES = "/api/v1/checkout/bundles"


@pytest.fixture
def finance(client, app):
    return register(client, app, role="finance_manager")


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture(autouse=True)
def _on(app):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    _enable(app)
    save_activation({"discountCodes": True})
    db.session.commit()


def _program_id(slug):
    from app.models.learning import LearningProgram

    return LearningProgram.query.filter_by(slug=slug).one().id


def _create(client, finance, **body):
    payload = {"code": "FICT10", "label": "Fictional launch", "kind": "percentage", "percentBps": 1000,
               "status": "enabled", "scope": "all", **body}
    return client.post(ADMIN, json=payload, headers=finance["headers"])


def _buy(client, slug, headers, path=COURSES, **body):
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{path}/{slug}", json=body, headers=headers)
    return res, init


def _poll(client, app, reference, headers, result=None):
    with patch("app.services.resource_payments.verify_transaction", return_value=result or _success(app, reference)):
        return client.get(f"/api/v1/resources/payments/{reference}", headers=headers).get_json()["data"]


def _redemption(reference):
    from app.models.discounts import DiscountRedemption
    from app.models.resource import ResourcePayment

    payment = ResourcePayment.query.filter_by(reference=reference).one()
    return DiscountRedemption.query.filter_by(resource_payment_id=payment.id).one_or_none()


def _list_price(client, slug, headers):
    """What the course costs without a code (a checkout we never finish)."""
    res, init = _buy(client, slug, headers)
    assert res.status_code == 201, res.get_json()
    return init.call_args.kwargs["amount_subunits"]


def _code_error(res):
    return res.status_code, res.get_json()["error"]["code"]


# --- D5.1 / D5.2 configuration ------------------------------------------------------------------

def test_only_finance_managers_create_codes_and_values_are_validated(client, app, finance, admin):
    slug, pid = _course(app)
    member, _ = _member(client, "d5-member@example.invalid")
    assert client.get(ADMIN, headers=member).status_code == 403
    assert client.get(ADMIN, headers=admin["headers"]).status_code == 200  # finance.view
    assert _create(client, admin).status_code == 403  # admin role lacks finance.manage
    bad = [
        {"percentBps": 0}, {"percentBps": 10000}, {"percentBps": 12.5},
        {"kind": "fixed", "percentBps": None},  # no fixed amounts
        {"kind": "fixed", "fixedAmounts": {"EUR": 500}},
        {"kind": "fixed", "fixedAmounts": {"KES": -5}},
        {"code": "x"}, {"amountMinor": 1},
        {"scope": "selected", "targets": []},
        {"startsAt": "2026-12-10T00:00:00Z", "endsAt": "2026-12-01T00:00:00Z"},
        {"restrictedToAccounts": True},
        {"accountEmails": ["nobody-d5@example.invalid"], "restrictedToAccounts": True},
    ]
    for override in bad:
        res = _create(client, finance, **override)
        assert res.status_code == 422, (override, res.get_json())
    # A partner course can't be targeted (O32).
    from tests.batch_d_helpers import make_org
    from app.extensions import db
    from app.models.learning import LearningProgram

    program = db.session.get(LearningProgram, pid)
    program.provider_organization_id = make_org(app)
    db.session.commit()
    res = _create(client, finance, scope="selected", targets=[{"type": "course", "id": pid}])
    assert _code_error(res) == (422, "target_not_eligible")
    ok = _create(client, finance)
    assert ok.status_code == 201 and ok.get_json()["data"]["code"] == "FICT10"
    assert _code_error(_create(client, finance, code="fict10")) == (409, "code_exists")


# --- D5.3 checkout ---------------------------------------------------------------------------------

def test_percentage_and_fixed_discounts_are_server_priced_and_snapshotted(client, app, finance, sent):
    from app.models.resource import ResourcePayment

    slug, pid = _course(app)
    headers, uid = _member(client, "d5-buyer@example.invalid")
    full = _list_price(client, slug, headers)
    code = _create(client, finance, scope="selected", targets=[{"type": "course", "id": pid}]).get_json()["data"]
    quote = client.post("/api/v1/checkout/discount-quote", json={"kind": "course", "slug": slug, "code": "fict10"},
                        headers=headers).get_json()["data"]
    expected_discount = full * 1000 // 10000
    assert quote["originalMinor"] == full and quote["discountMinor"] == expected_discount
    assert quote["payableMinor"] == full - expected_discount
    # Client-sent amounts are ignored; only the code text is read.
    res, init = _buy(client, slug, headers, discountCode=" fict10 ", amount=1, discountMinor=full, payableMinor=1)
    assert res.status_code == 201, res.get_json()
    assert init.call_args.kwargs["amount_subunits"] == full - expected_discount
    reference = res.get_json()["data"]["reference"]
    snap = ResourcePayment.query.filter_by(reference=reference).one().discount_snapshot
    assert snap["listMinor"] == full and snap["discountMinor"] == expected_discount and snap["code"] == "FICT10"
    assert _redemption(reference).status == "reserved"
    status = _poll(client, app, reference, headers)
    assert status["status"] == "consumed"
    row = _redemption(reference)
    assert row.status == "redeemed" and not row.redeemed_late and row.user_id == uid
    assert "Discount (FICT10)" in sent[-1][2]
    mine = client.get("/api/v1/purchases/mine", headers=headers).get_json()["data"]
    assert mine[0]["discount"]["discountMinor"] == expected_discount
    # Editing the code later never changes the historic snapshot.
    client.patch(f"{ADMIN}/{code['id']}", json={"percentBps": 5000, "status": "disabled"}, headers=finance["headers"])
    assert ResourcePayment.query.filter_by(reference=reference).one().discount_snapshot["discountMinor"] == \
        expected_discount
    # A used code can't be renamed.
    res = client.patch(f"{ADMIN}/{code['id']}", json={"code": "OTHER10"}, headers=finance["headers"])
    assert _code_error(res) == (409, "code_in_use")
    report = client.get(f"{ADMIN}/{code['id']}/redemptions", headers=finance["headers"]).get_json()["data"]
    assert report["totals"]["byCurrency"]["KES"]["discountMinor"] == expected_discount
    csv_text = client.get(f"{ADMIN}/{code['id']}/redemptions.csv", headers=finance["headers"]).get_data(as_text=True)
    assert reference in csv_text and "d5-buyer" not in csv_text

    # Fixed, currency-specific: a KES amount is never used for USD.
    _switch(True)
    from tests.test_course_bundles_d4 import _bundle_product, _configure  # noqa: F401
    admin_user = register(client, app, role="admin")
    bundle_slug, _ids = _on_sale(client, app, admin_user)
    _create(client, finance, code="FICTKES", kind="fixed", percentBps=None, fixedAmounts={"KES": 50000})
    buyer2, _ = _member(client, "d5-bundle@example.invalid")
    res, init = _buy(client, bundle_slug, buyer2, path=BUNDLES, currency="USD", discountCode="FICTKES")
    assert _code_error(res) == (422, "discount_currency") and not init.called
    res, init = _buy(client, bundle_slug, buyer2, path=BUNDLES, currency="KES", discountCode="FICTKES")
    assert res.status_code == 201 and init.call_args.kwargs["amount_subunits"] == 900000 - 50000


def test_checkout_refusals_never_reach_paystack(client, app, finance):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    slug, pid = _course(app)
    other_slug, _ = _course(app)
    headers, _ = _member(client, "d5-refused@example.invalid")
    full = _list_price(client, slug, headers)
    now = datetime.now(timezone.utc)
    cases = [
        ({"code": "FICTOFF", "status": "disabled"}, "discount_invalid"),
        ({"code": "FICTFUT", "startsAt": (now + timedelta(days=2)).isoformat()}, "discount_not_started"),
        ({"code": "FICTOLD", "startsAt": (now - timedelta(days=9)).isoformat(),
          "endsAt": (now - timedelta(days=1)).isoformat()}, "discount_expired"),
        ({"code": "FICTOTHER", "scope": "selected", "targets": [{"type": "course", "id": _program_id(other_slug)}]},
         "discount_not_eligible"),
        ({"code": "FICTMIN", "minPurchase": {"KES": full + 1}}, "discount_minimum"),
        ({"code": "FICTUSD", "currencies": ["USD"]}, "discount_currency"),
        ({"code": "FICTBIG", "kind": "fixed", "percentBps": None, "fixedAmounts": {"KES": full}},
         "discount_exceeds_price"),
    ]
    for body, error in cases:
        assert _create(client, finance, **body).status_code == 201, body
        res, init = _buy(client, slug, headers, discountCode=body["code"])
        assert _code_error(res) == (422, error) and not init.called, (body, res.get_json())
    res, init = _buy(client, slug, headers, discountCode="NOSUCHCODE")
    assert _code_error(res) == (422, "discount_invalid") and not init.called
    _create(client, finance, code="FICTGOOD")
    save_activation({"discountCodes": False})
    db.session.commit()
    res, init = _buy(client, slug, headers, discountCode="FICTGOOD")
    assert _code_error(res) == (422, "discounts_disabled") and not init.called


# --- D5.4 / D5.5 limits, guests and concurrency -------------------------------------------------

def test_per_customer_total_first_purchase_and_guest_rules(client, app, finance, sent):
    a_slug, _ = _course(app, mode="purchase_first")
    b_slug, _ = _course(app)
    c_slug, _ = _course(app)
    _create(client, finance, code="FICTONCE", maxPerCustomer=1)
    _create(client, finance, code="FICTFIRST", firstPurchaseOnly=True)
    buyer, _ = _member(client, "d5-limits@example.invalid")
    ref = _buy(client, b_slug, buyer, discountCode="FICTONCE")[0].get_json()["data"]["reference"]
    _poll(client, app, ref, buyer)
    res, init = _buy(client, c_slug, buyer, discountCode="FICTONCE")
    assert _code_error(res) == (422, "discount_customer_limit") and not init.called
    res, _ = _buy(client, c_slug, buyer, discountCode="FICTFIRST")
    assert _code_error(res) == (422, "discount_first_purchase")
    fresh, _ = _member(client, "d5-first@example.invalid")
    assert _buy(client, c_slug, fresh, discountCode="FICTFIRST")[0].status_code == 201
    # Guests can't use codes whose limits need a verified account.
    guest = {"email": "d5-guest@example.invalid", "termsAccepted": True, "ageConfirmed": True}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{COURSES}/{a_slug}", json={**guest, "discountCode": "FICTONCE"})
    assert _code_error(res) == (422, "discount_account_required") and not init.called
    _create(client, finance, code="FICTOPEN", maxRedemptions=5)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{COURSES}/{a_slug}", json={**guest, "discountCode": "FICTOPEN"})
    assert res.status_code == 201 and init.called
    # Account-specific codes.
    _create(client, finance, code="FICTVIP", restrictedToAccounts=True, accountEmails=["d5-first@example.invalid"])
    assert _code_error(_buy(client, c_slug, buyer, discountCode="FICTVIP")[0]) == (422, "discount_not_eligible")


def test_concurrent_buyers_cannot_both_take_the_last_use(client, app, finance):
    from app.extensions import db
    from app.models.discounts import DiscountRedemption
    from app.models.learning import LearningProgram
    from app.models.user import User
    from app.services.resource_payments import start_course_checkout

    slug, pid = _course(app)
    _create(client, finance, code="FICTLAST", maxRedemptions=1)
    emails = [f"d5-race-{i}@example.invalid" for i in range(4)]
    for e in emails:
        _member(client, e)
    barrier, results = threading.Barrier(4), []

    def buy(email):
        with app.app_context():
            user = User.query.filter_by(email=email).one()
            program = db.session.get(LearningProgram, pid)
            barrier.wait()
            try:
                start_course_checkout(user, program, discount_code="FICTLAST")
                results.append("ok")
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                results.append(getattr(exc, "code", repr(exc)))

    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        threads = [threading.Thread(target=buy, args=(e,)) for e in emails]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
    assert results.count("ok") == 1 and results.count("discount_limit_reached") == 3, results
    assert DiscountRedemption.query.count() == 1


def test_failed_abandoned_and_expired_checkouts_give_the_use_back(client, app, finance):
    from app.extensions import db
    from app.services.discounts import release_expired

    slug, _ = _course(app)
    _create(client, finance, code="FICTONE", maxRedemptions=1)
    first, _ = _member(client, "d5-fail-1@example.invalid")
    second, _ = _member(client, "d5-fail-2@example.invalid")
    third, _ = _member(client, "d5-fail-3@example.invalid")
    ref = _buy(client, slug, first, discountCode="FICTONE")[0].get_json()["data"]["reference"]
    # The use is held while the payment is pending.
    assert _code_error(_buy(client, slug, second, discountCode="FICTONE")[0]) == (422, "discount_limit_reached")
    _poll(client, app, ref, first, result={"status": "failed", "reference": ref})
    assert _redemption(ref).status == "released" and _redemption(ref).release_reason == "payment_failed"
    ref2 = _buy(client, slug, second, discountCode="FICTONE")[0].get_json()["data"]["reference"]
    _poll(client, app, ref2, second, result={"status": "abandoned", "reference": ref2})
    assert _redemption(ref2).status == "released"
    # Initialization failure releases too.
    from app.services.paystack import PaystackAPIError
    with patch("app.services.resource_payments.initialize_transaction", side_effect=PaystackAPIError("down")):
        res = client.post(f"{COURSES}/{slug}", json={"discountCode": "FICTONE"}, headers=third)
    assert res.status_code == 502
    # An abandoned (never verified) reservation stops counting when it expires.
    ref3 = _buy(client, slug, third, discountCode="FICTONE")[0].get_json()["data"]["reference"]
    row = _redemption(ref3)
    row.reserved_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()
    late_buyer, _ = _member(client, "d5-fail-4@example.invalid")
    ref4 = _buy(client, slug, late_buyer, discountCode="FICTONE")[0].get_json()["data"]["reference"]
    assert release_expired() >= 1 and _redemption(ref3).status == "released"
    # If the expired checkout is paid after all, it's honoured and flagged.
    status = _poll(client, app, ref3, third)
    assert status["status"] == "consumed" and _redemption(ref3).status == "redeemed" and _redemption(ref3).redeemed_late
    assert _redemption(ref4).status == "reserved"


def test_duplicate_callbacks_price_mismatch_and_refunds(client, app, finance, admin, sent):
    from app.extensions import db
    from app.models.discounts import DiscountCode, DiscountRedemption
    from app.services.resource_payments import consume_verified_resource_payment

    slug, _ = _course(app)
    other_slug, _ = _course(app)
    _create(client, finance, code="FICTREF", maxRedemptions=1)
    buyer, _ = _member(client, "d5-ref@example.invalid")
    ref = _buy(client, slug, buyer, discountCode="FICTREF")[0].get_json()["data"]["reference"]
    _poll(client, app, ref, buyer)
    for _ in range(3):  # webhook / poll replays
        assert consume_verified_resource_payment(ref)["outcome"] == "already_consumed"
    assert DiscountRedemption.query.filter_by(status="redeemed").count() == 1

    # Price mismatch: Paystack reports the undiscounted amount -> not consumed.
    _create(client, finance, code="FICTMIS")
    other, _ = _member(client, "d5-mismatch@example.invalid")
    full = _list_price(client, other_slug, other)
    ref_m = _buy(client, other_slug, other, discountCode="FICTMIS")[0].get_json()["data"]["reference"]
    status = _poll(client, app, ref_m, other, result={**_success(app, ref_m), "amount": full})
    assert status["status"] != "consumed" and _redemption(ref_m).status == "reserved"

    # A full refund marks the redemption refunded; the use does NOT come back by default.
    res = client.post(f"/api/v1/admin/commerce/purchases/{ref}/revoke", json={"status": "refunded", "reason": "Fictional"},
                      headers=admin["headers"])
    assert res.status_code == 200, res.get_json()
    assert _redemption(ref).status == "refunded"
    next_buyer, _ = _member(client, "d5-next@example.invalid")
    assert _code_error(_buy(client, other_slug, next_buyer, discountCode="FICTREF")[0]) == \
        (422, "discount_limit_reached")
    # Only when the approved policy says so.
    code = DiscountCode.query.filter_by(code="FICTREF").one()
    client.patch(f"{ADMIN}/{code.id}", json={"refundRestoresUse": True}, headers=finance["headers"])
    db.session.expire_all()
    assert _buy(client, other_slug, next_buyer, discountCode="FICTREF")[0].status_code == 201


def test_partner_courses_and_untouched_checkouts(client, app, finance, sent):
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.services.commerce_activation import is_enabled
    from tests.batch_d_helpers import make_org

    _create(client, finance, code="FICTALL")
    slug, pid = _course(app)
    buyer, _ = _member(client, "d5-plain@example.invalid")
    # Regression: no code -> the same list price as before D5, no redemption.
    res, init = _buy(client, slug, buyer)
    reference = res.get_json()["data"]["reference"]
    assert res.status_code == 201 and _redemption(reference) is None
    status = _poll(client, app, reference, buyer)
    assert status["status"] == "consumed"
    # Partner promotions stay blocked in code (O32), whatever the scope says.
    assert is_enabled("partnerPromotions") is False
    from app.services.discounts import evaluate, DiscountCode
    program = db.session.get(LearningProgram, pid)
    program.provider_organization_id = make_org(app)
    db.session.commit()
    code = DiscountCode.query.filter_by(code="FICTALL").one()
    from app.utils.responses import ApiError
    with pytest.raises(ApiError) as exc:
        evaluate(code, user=None, item=program, currency="KES", list_minor=490000)
    assert exc.value.code == "discount_not_eligible"
