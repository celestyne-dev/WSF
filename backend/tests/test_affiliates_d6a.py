"""Batch D6a: affiliates, referral attribution, conversions and commissions.
Paystack and email are mocked; every person, code, rate and amount is
FICTIONAL test data (no real commercial terms)."""
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import active_partner, register
from tests.test_course_purchases import _course
from tests.test_guest_checkout import _enable, _init, _success, sent  # noqa: F401

ADM = "/api/v1/admin/affiliates"
ME = "/api/v1/affiliate"
COURSES = "/api/v1/checkout/courses"
COM = "/api/v1/admin/commerce"
FIN = "/api/v1/admin/finance"
PRICE = 490000  # the fictional course: KES 4,900.00


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


@pytest.fixture
def orders(client, app):
    return register(client, app, role="super_admin")


def _flags(**flags):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    save_activation(flags)
    db.session.commit()


@pytest.fixture(autouse=True)
def _on(app):
    _enable(app)
    _flags(affiliateProgram=True)


def _member(client, email):
    """A fictional member made directly in the database, then signed in (the
    signup endpoint's own rate limit would otherwise cap users per test)."""
    from app.extensions import db
    from app.models.user import Role, User
    from tests.conftest import auth_headers

    user = User(email=email, first_name="Fictional", last_name="Member")
    user.set_password("supersecret1")
    member = Role.query.filter_by(name="member").first()
    if member is not None:
        user.roles.append(member)
    db.session.add(user)
    db.session.commit()
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "supersecret1"}).get_json()
    assert token.get("data"), token
    return auth_headers(token["data"]["access_token"]), user.id


def _err(res):
    return res.status_code, (res.get_json().get("error") or {}).get("code")


def _affiliate(client, app, admin, fin, email="d6a-aff@example.invalid", **agreement):
    """An approved fictional affiliate with an ACTIVE agreement and one code."""
    headers, uid = _member(client, email)
    res = client.post(f"{ME}/apply", json={"displayName": "Fictional Career Coach", "kind": "coach",
                                           "applicationNote": "Fictional newsletter readers."}, headers=headers)
    assert res.status_code == 201, res.get_json()
    aid = res.get_json()["data"]["id"]
    assert client.post(f"{ADM}/{aid}/status", json={"status": "approved"}, headers=admin["headers"]).status_code == 200
    body = {"commissionKind": "percentage", "commissionBps": 1250, "currencies": ["KES", "USD"], "scope": "all",
            "attributionDays": 30, "holdingDays": 0, "effectiveFrom": "2026-01-01",
            "termsDocumentReference": "FICTIONAL-AFF-1", **agreement}
    res = client.post(f"{ADM}/{aid}/agreements", json=body, headers=admin["headers"])
    assert res.status_code == 201, res.get_json()
    gid = res.get_json()["data"]["id"]
    res = client.post(f"{ADM}/agreements/{gid}/activate", headers=fin["headers"])
    assert res.status_code == 200, res.get_json()
    code = client.post(f"{ADM}/{aid}/codes", json={"code": f"FICT-{aid}"}, headers=admin["headers"])
    assert code.status_code == 201, code.get_json()
    return {"id": aid, "headers": headers, "user_id": uid, "agreement_id": gid,
            "code": code.get_json()["data"]["code"]}


def _buy(client, slug, headers, **body):
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"{COURSES}/{slug}", json=body, headers=headers)
    return res, init


def _verify(client, app, reference, headers, result=None):
    with patch("app.services.resource_payments.verify_transaction", return_value=result or _success(app, reference)):
        return client.get(f"/api/v1/resources/payments/{reference}", headers=headers).get_json()["data"]


def _conversions(reference=None):
    from app.models.affiliates import AffiliateConversion

    q = AffiliateConversion.query
    return q.filter_by(payment_reference=reference).all() if reference else q.all()


def _commission(conversion):
    """The commission currently due on a conversion (derived)."""
    from app.extensions import db
    from app.services.affiliates import desired_commission

    db.session.refresh(conversion)
    return desired_commission(conversion)


def _sold(client, app, aff, buyer_email="d6a-buyer@example.invalid", slug=None, **referral):
    slug = slug or _course(app)[0]
    headers, _ = _member(client, buyer_email)
    ref = {"code": aff["code"], **referral} if referral.get("source") else aff["code"]
    res, init = _buy(client, slug, headers, referral=ref)
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    _verify(client, app, reference, headers)
    return reference, headers, init


# --- D6A.1 / D6A.2 onboarding and agreements --------------------------------------------------------

def test_application_needs_approval_and_grants_no_partner_or_staff_rights(client, app, admin, fin):
    from app.models.partners import PartnerMember

    _flags(affiliateProgram=False)
    headers, uid = _member(client, "d6a-apply@example.invalid")
    body = {"displayName": "Fictional Trainer", "kind": "trainer", "applicationNote": "Fictional workshops."}
    assert _err(client.post(f"{ME}/apply", json=body, headers=headers)) == (409, "feature_disabled")
    _flags(affiliateProgram=True)
    res = client.post(f"{ME}/apply", json=body, headers=headers)
    assert res.status_code == 201 and res.get_json()["data"]["status"] == "applied"
    aid = res.get_json()["data"]["id"]
    assert _err(client.post(f"{ME}/apply", json=body, headers=headers)) == (409, "already_applied")
    # Not approved yet: no dashboard figures.
    assert _err(client.get(f"{ME}/conversions", headers=headers)) == (403, "affiliate_not_approved")
    assert client.post(f"{ADM}/{aid}/status", json={"status": "approved"}, headers=headers).status_code == 403
    assert client.post(f"{ADM}/{aid}/status", json={"status": "approved"}, headers=admin["headers"]).status_code == 200
    # Approval grants nothing else.
    assert PartnerMember.query.filter_by(user_id=uid).count() == 0
    assert client.get(f"{COM}/partners", headers=headers).status_code == 403
    assert client.get(ADM, headers=headers).status_code == 403
    assert client.get(f"{ADM}/conversions", headers=headers).status_code == 403
    assert client.get(f"{ME}/conversions", headers=headers).status_code == 200
    # Suspension and termination need a reason; terminated is final.
    assert _err(client.post(f"{ADM}/{aid}/status", json={"status": "suspended"},
                            headers=admin["headers"])) == (422, "validation_error")
    assert client.post(f"{ADM}/{aid}/status", json={"status": "terminated", "reason": "Fictional end"},
                       headers=admin["headers"]).status_code == 200
    assert _err(client.post(f"{ADM}/{aid}/status", json={"status": "approved"},
                            headers=admin["headers"])) == (409, "invalid_transition")


def test_agreement_terms_are_never_defaulted_and_need_a_financial_approver(client, app, admin, fin):
    headers, _ = _member(client, "d6a-terms@example.invalid")
    aid = client.post(f"{ME}/apply", json={"displayName": "Fictional Leader", "kind": "community_leader",
                                           "applicationNote": "Fictional."}, headers=headers).get_json()["data"]["id"]
    client.post(f"{ADM}/{aid}/status", json={"status": "approved"}, headers=admin["headers"])
    assert _err(client.post(f"{ADM}/{aid}/agreements", json={"recurringCommission": True},
                            headers=admin["headers"])) == (422, "recurring_not_approved")
    draft = client.post(f"{ADM}/{aid}/agreements", json={}, headers=admin["headers"]).get_json()["data"]
    assert len(draft["problems"]) >= 6  # rate, currency, items, attribution, holding, date, reference
    assert draft["attributionDays"] is None and draft["holdingDays"] is None and draft["commissionBps"] is None
    # admin (partners.manage) can draft but not activate commission terms.
    assert client.post(f"{ADM}/agreements/{draft['id']}/activate", headers=admin["headers"]).status_code == 403
    res = client.post(f"{ADM}/agreements/{draft['id']}/activate", headers=fin["headers"])
    assert _err(res) == (422, "agreement_incomplete")
    for bad in ({"commissionBps": 0}, {"commissionBps": 10001}, {"currencies": ["EUR"]}, {"attributionDays": 0},
                {"commissionFixed": {"KES": -1}}, {"basis": "list_price"}, {"targets": [{"type": "course", "id": 0}]}):
        assert client.patch(f"{ADM}/agreements/{draft['id']}", json=bad,
                            headers=admin["headers"]).status_code == 422, bad
    ok = client.patch(f"{ADM}/agreements/{draft['id']}", json={
        "commissionBps": 1000, "currencies": ["KES"], "scope": "all", "attributionDays": 14, "holdingDays": 7,
        "effectiveFrom": "2026-01-01", "termsDocumentReference": "FICTIONAL-AFF-2"}, headers=admin["headers"])
    assert ok.get_json()["data"]["problems"] == []
    assert client.post(f"{ADM}/agreements/{draft['id']}/activate", headers=fin["headers"]).status_code == 200
    assert _err(client.patch(f"{ADM}/agreements/{draft['id']}", json={"commissionBps": 2000},
                             headers=admin["headers"])) == (409, "agreement_frozen")


# --- D6A.3 / D6A.4 / D6A.5 attribution and conversions ------------------------------------------------

def test_referral_never_changes_the_price_and_only_a_verified_payment_earns(client, app, admin, fin, sent):
    from app.models.resource import ResourcePayment

    aff = _affiliate(client, app, admin, fin)
    slug, _ = _course(app)
    headers, _ = _member(client, "d6a-buyer1@example.invalid")
    res, init = _buy(client, slug, headers, referral={"code": aff["code"].lower(), "amount": 1, "commissionMinor": 9})
    assert res.status_code == 201, res.get_json()
    assert init.call_args.kwargs["amount_subunits"] == PRICE
    reference = res.get_json()["data"]["reference"]
    snap = ResourcePayment.query.filter_by(reference=reference).one().affiliate_snapshot
    assert snap["commissionMinor"] == PRICE * 1250 // 10000 and snap["source"] == "checkout_code"
    assert _conversions() == []  # checkout start earns nothing
    # A failed payment earns nothing.
    _verify(client, app, reference, headers, {**_success(app, reference), "status": "failed"})
    assert _conversions() == []
    # A verified one earns once, however often it is confirmed.
    res, _ = _buy(client, slug, headers, referral=aff["code"])
    reference = res.get_json()["data"]["reference"]
    for _ in range(3):
        _verify(client, app, reference, headers)
    (conversion,) = _conversions(reference)
    assert conversion.commission_minor == 61250 and conversion.review_status == "clear"
    assert _commission(conversion) == 61250 and conversion.settled_minor == 0


def test_invalid_expired_ineligible_and_disabled_codes(client, app, admin, fin):
    import datetime as dt

    from app.models.resource import ResourcePayment

    aff = _affiliate(client, app, admin, fin, currencies=["USD"])
    slug, _ = _course(app)
    headers, _ = _member(client, "d6a-buyer2@example.invalid")
    assert _err(_buy(client, slug, headers, referral="NOPE-0000")[0]) == (422, "referral_invalid")
    # KES course, USD-only agreement
    assert _err(_buy(client, slug, headers, referral=aff["code"])[0]) == (422, "referral_not_eligible")
    # The same problems on a LINK referral are ignored: the purchase goes ahead without one.
    now = dt.datetime.now(dt.timezone.utc)
    for captured in (now.isoformat(), (now - dt.timedelta(days=40)).isoformat(), "garbage"):
        res, _ = _buy(client, slug, headers, referral={"code": aff["code"], "source": "link", "capturedAt": captured})
        assert res.status_code == 201
        assert ResourcePayment.query.filter_by(reference=res.get_json()["data"]["reference"]).one() \
            .affiliate_snapshot is None
    _flags(affiliateProgram=False)
    assert _err(_buy(client, slug, headers, referral=aff["code"])[0]) == (422, "referrals_disabled")


def test_link_attribution_respects_the_agreed_period(client, app, admin, fin):
    import datetime as dt

    from app.models.resource import ResourcePayment

    aff = _affiliate(client, app, admin, fin, attributionDays=7)
    slug, _ = _course(app)
    headers, _ = _member(client, "d6a-buyer3@example.invalid")
    now = dt.datetime.now(dt.timezone.utc)

    def snap(captured):
        res, _ = _buy(client, slug, headers, referral={"code": aff["code"], "source": "link", "capturedAt": captured})
        assert res.status_code == 201
        return ResourcePayment.query.filter_by(reference=res.get_json()["data"]["reference"]).one().affiliate_snapshot

    assert snap((now - dt.timedelta(days=6)).isoformat())["source"] == "link"
    assert snap((now - dt.timedelta(days=8)).isoformat()) is None
    assert snap((now + dt.timedelta(days=1)).isoformat()) is None  # a future time is tampering


def test_expired_agreement_and_suspended_affiliate_stop_new_attribution(client, app, admin, fin):
    from app.extensions import db
    from app.models.affiliates import AffiliateAgreement

    aff = _affiliate(client, app, admin, fin)
    slug, _ = _course(app)
    headers, _ = _member(client, "d6a-buyer4@example.invalid")
    agreement = db.session.get(AffiliateAgreement, aff["agreement_id"])
    agreement.expires_on = __import__("datetime").date(2026, 1, 31)
    db.session.commit()
    assert _err(_buy(client, slug, headers, referral=aff["code"])[0]) == (422, "referral_invalid")
    agreement.expires_on = None
    db.session.commit()
    assert _buy(client, slug, headers, referral=aff["code"])[0].status_code == 201
    client.post(f"{ADM}/{aff['id']}/status", json={"status": "suspended", "reason": "Fictional"},
                headers=admin["headers"])
    assert _err(_buy(client, slug, headers, referral=aff["code"])[0]) == (422, "referral_invalid")


def test_self_referral_is_refused_and_lookalike_emails_are_only_held(client, app, admin, fin, sent):
    aff = _affiliate(client, app, admin, fin, email="d6a-self@example.invalid")
    slug, _ = _course(app)
    assert _err(_buy(client, slug, aff["headers"], referral=aff["code"])[0]) == (422, "self_referral")
    res, _ = _buy(client, slug, aff["headers"], referral={"code": aff["code"], "source": "link",
                                                           "capturedAt": "2026-12-06T00:00:00Z"})
    assert res.status_code == 201  # silently no referral
    # A +tag variant of the affiliate's email is a signal: held for a person, never rejected.
    reference, _, _ = _sold(client, app, aff, buyer_email="d6a-self+x@example.invalid")
    (conversion,) = _conversions(reference)
    assert conversion.review_status == "held" and "possible_self_referral" in conversion.flags


# --- D6A.6 commission: refunds, rounding, partner interaction, currencies ---------------------------------

def test_full_and_partial_refunds_reverse_commission_pro_rata(client, app, admin, fin, orders, sent):
    aff = _affiliate(client, app, admin, fin, commissionBps=1333)
    reference, _, _ = _sold(client, app, aff)
    (conversion,) = _conversions(reference)
    commission = PRICE * 1333 // 10000  # 65317 (floor)
    assert conversion.commission_minor == commission == 65317
    r = client.post(f"{COM}/purchases/{reference}/partial-refund",
                    json={"amountMinor": 100001, "reason": "Fictional", "idempotencyKey": "RF-D6A-1"},
                    headers=orders["headers"])
    assert r.status_code in (200, 201), r.get_json()
    expected = commission - commission * 100001 // PRICE
    assert _commission(conversion) == expected
    # Replaying the same partial refund changes nothing.
    client.post(f"{COM}/purchases/{reference}/partial-refund",
                json={"amountMinor": 100001, "reason": "Fictional", "idempotencyKey": "RF-D6A-1"},
                headers=orders["headers"])
    assert _commission(conversion) == expected
    r = client.post(f"{COM}/purchases/{reference}/revoke", json={"status": "refunded", "reason": "Fictional"},
                    headers=orders["headers"])
    assert r.status_code == 200, r.get_json()
    assert _commission(conversion) == 0
    assert conversion.commission_minor == 65317  # the snapshot itself never changes


def test_partner_course_commission_needs_both_approvals_and_never_exceeds_revenue(client, app, admin, fin, sent):
    from app.models.finance import PartnerSale
    from tests.test_partner_checkout_d2 import _slug

    ids = active_partner(client, app, admin, fin, affiliateEligible=True, affiliateCommissionBearer="partner")
    client.put(f"{COM}/partners/{ids['partner_id']}", json={"financiallyEligible": True}, headers=admin["headers"])
    _flags(affiliateProgram=True, partnerCheckout=True)
    slug = _slug(app, ids["program_id"])
    aff = _affiliate(client, app, admin, fin, commissionBps=7000)
    headers, _ = _member(client, "d6a-pbuyer@example.invalid")
    # The affiliate agreement doesn't cover partner courses (the default).
    assert _err(_buy(client, slug, headers, referral=aff["code"])[0]) == (422, "referral_not_eligible")
    aff2 = _affiliate(client, app, admin, fin, email="d6a-aff2@example.invalid", commissionBps=7000,
                      partnerCoursesEligible=True)
    res, init = _buy(client, slug, headers, referral=aff2["code"])
    assert res.status_code == 201, res.get_json()
    charged = init.call_args.kwargs["amount_subunits"]
    reference = res.get_json()["data"]["reference"]
    _verify(client, app, reference, headers)
    sale = PartnerSale.query.filter_by(payment_reference=reference).one()
    (conversion,) = _conversions(reference)
    gross_partner = charged * 6000 // 10000
    # 70 % of the price is more than the partner's 60 % share it is charged against: capped, flagged.
    assert conversion.commission_minor == gross_partner and conversion.commission_capped
    assert "commission_capped" in conversion.flags and conversion.bearer == "partner"
    assert conversion.partner_sale_id == sale.id
    assert sale.affiliate_commission_minor == gross_partner and sale.partner_share_minor == 0
    assert sale.partner_share_minor + sale.wsf_share_minor + sale.affiliate_commission_minor == charged
    # A partner-sale refund reverses the commission too.
    r = client.post(f"{FIN}/sales/{sale.id}/adjustments", json={
        "kind": "refund", "amountMinor": charged, "externalReference": "RF-D6A-P", "reason": "Fictional"},
        headers=fin["headers"])
    assert r.status_code == 200, r.get_json()
    assert _commission(conversion) == 0


def test_commission_cap_arithmetic_holds_for_every_split():
    from app.services.affiliates import commission_cap

    for charged in (1, 7, 99, 250000, 333333):
        for bps in (1, 3333, 6000, 9999, 10000):
            for bearer in ("wsf", "partner", "shared"):
                c = commission_cap(charged, bps, bearer)
                gross = charged * bps // 10000
                part = c if bearer == "partner" else (c * bps // 10000 if bearer == "shared" else 0)
                assert 0 <= c <= charged and part <= gross
                assert charged - c - (gross - part) >= 0, (charged, bps, bearer, c)


def test_currencies_stay_separate(client, app, admin, fin, sent):
    aff = _affiliate(client, app, admin, fin)
    _sold(client, app, aff)
    usd_slug, _ = _course(app, price=40, currency="USD")
    _sold(client, app, aff, buyer_email="d6a-usd@example.invalid", slug=usd_slug)
    balances = {b["currency"]: b for b in client.get(f"{ME}/balances", headers=aff["headers"]).get_json()["data"]}
    assert balances["KES"]["earnedMinor"] == 61250
    assert balances["USD"]["earnedMinor"] == 4000 * 1250 // 10000
    assert balances["KES"]["payableNowMinor"] == 61250 and balances["USD"]["payableNowMinor"] == 500


def test_later_agreement_version_never_changes_past_commission(client, app, admin, fin, sent):
    from app.extensions import db
    from sqlalchemy.exc import DBAPIError

    aff = _affiliate(client, app, admin, fin)
    reference, _, _ = _sold(client, app, aff)
    v2 = client.post(f"{ADM}/{aff['id']}/agreements", json={
        "commissionBps": 3000, "currencies": ["KES"], "scope": "all", "attributionDays": 30, "holdingDays": 0,
        "effectiveFrom": "2026-01-01", "termsDocumentReference": "FICTIONAL-AFF-V2"}, headers=admin["headers"])
    assert client.post(f"{ADM}/agreements/{v2.get_json()['data']['id']}/activate",
                       headers=fin["headers"]).status_code == 200
    (conversion,) = _conversions(reference)
    assert conversion.commission_minor == 61250 and conversion.agreement_version == 1
    with pytest.raises(DBAPIError):
        db.session.execute(db.text("UPDATE affiliate_conversions SET commission_minor = 1 WHERE id = :i"),
                           {"i": conversion.id})
        db.session.flush()
    db.session.rollback()


# --- D6A.7 review and fraud safeguards ------------------------------------------------------------

def test_repeat_buyer_is_held_and_only_a_person_rejects(client, app, admin, fin, sent):
    aff = _affiliate(client, app, admin, fin)
    first, headers, _ = _sold(client, app, aff, buyer_email="d6a-rep@example.invalid")
    slug2, _ = _course(app)
    res, _ = _buy(client, slug2, headers, referral=aff["code"])
    second = res.get_json()["data"]["reference"]
    _verify(client, app, second, headers)
    (c1,) = _conversions(first)
    (c2,) = _conversions(second)
    assert c1.review_status == "clear" and c2.review_status == "held" and "repeat_buyer" in c2.flags
    bal = client.get(f"{ME}/balances", headers=aff["headers"]).get_json()["data"][0]
    assert bal["heldMinor"] == 61250 and bal["payableNowMinor"] == 61250
    url = f"{ADM}/conversions/{c2.id}/review"
    assert client.post(url, json={"action": "reject", "note": "x"}, headers=aff["headers"]).status_code == 403
    assert client.post(url, json={"action": "reject", "note": "x"}, headers=admin["headers"]).status_code == 403
    assert _err(client.post(url, json={"action": "reject"}, headers=fin["headers"])) == (422, "validation_error")
    r = client.post(url, json={"action": "reject", "note": "Fictional duplicate purchase"}, headers=fin["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["state"] == "reversed"
    assert _commission(c2) == 0 and r.get_json()["data"]["currentCommission"]["minor"] == 0
    assert _err(client.post(url, json={"action": "clear"}, headers=fin["headers"])) == (409, "invalid_transition")


def test_chargeback_holds_then_restores_on_a_won_dispute(client, app, admin, fin, sent):
    aff = _affiliate(client, app, admin, fin)
    reference, _, _ = _sold(client, app, aff)
    (c,) = _conversions(reference)
    url = f"{ADM}/conversions/{c.id}/chargeback"
    r = client.post(url, json={"amountMinor": PRICE, "reference": "CB-FICT-1"}, headers=fin["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["state"] == "held"
    assert _commission(c) == 0
    assert client.post(url, json={"outcome": "won"}, headers=fin["headers"]).status_code == 200
    assert _commission(c) == 61250


# --- D6A.8 dashboard and isolation --------------------------------------------------------------------

def test_dashboard_shows_only_the_affiliates_own_aggregate_data(client, app, admin, fin, sent):
    a = _affiliate(client, app, admin, fin, email="d6a-a@example.invalid")
    b = _affiliate(client, app, admin, fin, email="d6a-b@example.invalid")
    _sold(client, app, a, buyer_email="d6a-private-buyer@example.invalid")
    rows = client.get(f"{ME}/conversions", headers=a["headers"]).get_json()["data"]
    assert len(rows) == 1
    text = str(rows)
    assert "d6a-private-buyer" not in text and "paymentReference" not in text and "wsfcourse" not in text
    assert client.get(f"{ME}/conversions", headers=b["headers"]).get_json()["data"] == []
    assert client.get(f"{ME}/balances", headers=b["headers"]).get_json()["data"][0]["earnedMinor"] == 0
    stranger, _ = _member(client, "d6a-stranger@example.invalid")
    assert _err(client.get(f"{ME}/conversions", headers=stranger)) == (404, "not_affiliate")
    assert client.get(f"{ME}/conversions").status_code == 401
    me = client.get(f"{ME}/me", headers=a["headers"]).get_json()["data"]
    assert me["agreement"]["commissionPercent"] == "12.5" and me["codes"][0]["code"] == a["code"]
    # Staff see the review fields.
    staff = client.get(f"{ADM}/conversions", headers=fin["headers"]).get_json()["data"]
    assert staff[0]["paymentReference"].startswith("wsfcourse")


def test_link_generator_only_builds_internal_links_to_eligible_pages(client, app, admin, fin):
    a = _affiliate(client, app, admin, fin, email="d6a-links@example.invalid")
    b = _affiliate(client, app, admin, fin, email="d6a-links-b@example.invalid")
    _, pid = _course(app)
    ok = client.post(f"{ME}/links", json={"code": a["code"], "type": "course", "id": pid}, headers=a["headers"])
    assert ok.status_code == 200, ok.get_json()
    assert ok.get_json()["data"]["path"].startswith("/learning/") and ok.get_json()["data"]["url"].endswith(
        f"?ref={a['code']}")
    for body in ({"code": a["code"], "path": "https://evil.example"}, {"code": a["code"], "section": "//evil"},
                 {"code": b["code"], "section": "home"}, {"code": a["code"], "type": "course", "id": 999999}):
        assert client.post(f"{ME}/links", json=body, headers=a["headers"]).status_code == 422, body
    assert client.post(f"{ME}/links", json={"code": a["code"], "section": "learning"},
                       headers=a["headers"]).get_json()["data"]["path"] == "/learning"


def test_visit_counting_is_deferred_and_nothing_is_tracked(client, app, admin, fin):
    from app.extensions import db

    a = _affiliate(client, app, admin, fin)
    # The visit endpoint no longer exists and no visit table is kept.
    assert client.post("/api/v1/referrals/visit", json={"code": a["code"]}).status_code in (404, 405)
    assert "affiliate_visit_daily" not in db.metadata.tables
    assert "visits" not in client.get(f"{ME}/me", headers=a["headers"]).get_json()["data"]
    info = client.get(f"/api/v1/referrals/{a['code']}").get_json()["data"]
    assert info["valid"] and info["affiliateName"] == "Fictional Career Coach" and "email" not in str(info)
    assert client.get("/api/v1/referrals/NOPE-1234").get_json()["data"] == {"valid": False}


# --- D6A.9 occasional manual payment ------------------------------------------------------------------

def test_manual_payment_needs_activation_eligibility_minimum_and_is_refund_aware(client, app, admin, fin, orders,
                                                                                 sent):
    import datetime as dt

    aff = _affiliate(client, app, admin, fin, minimumPayout={"KES": 70000})
    first, _, _ = _sold(client, app, aff)
    body = {"partyType": "affiliate", "partyId": aff["id"], "currency": "KES", "externalReference": "MPESA-AFF-1",
            "paidOn": dt.date.today().isoformat(), "paymentMethod": "M-Pesa", "confirmed": True}
    pay = lambda b: client.post(f"{FIN}/settlements", json=b, headers=fin["headers"])  # noqa: E731
    assert _err(pay(body)) == (409, "feature_disabled")
    _flags(affiliateProgram=True, affiliatePayouts=True)
    assert _err(pay(body)) == (409, "not_payout_eligible")
    assert client.patch(f"{ADM}/{aff['id']}", json={"payoutEligible": True},
                        headers=admin["headers"]).status_code == 403  # finance only
    assert client.patch(f"{ADM}/{aff['id']}", json={"payoutEligible": True},
                        headers=fin["headers"]).status_code == 200
    assert _err(pay(body)) == (422, "below_minimum")
    _sold(client, app, aff, buyer_email="d6a-second@example.invalid")
    res = pay(body)
    assert res.status_code == 201, res.get_json()
    assert res.get_json()["data"]["amount"]["minor"] == 122500 and len(res.get_json()["data"]["items"]) == 2
    assert pay(body).status_code == 200  # replay: the same record
    assert _err(pay(dict(body, externalReference="MPESA-AFF-2"))) == (409, "nothing_to_settle")
    bal = client.get(f"{ME}/balances", headers=aff["headers"]).get_json()["data"][0]
    assert (bal["settledMinor"], bal["outstandingMinor"]) == (122500, 0)
    payments = client.get(f"{ME}/payments", headers=aff["headers"]).get_json()["data"]
    assert payments[0]["externalReference"] == "MPESA-AFF-1" and "recordedBy" not in payments[0]
    # A refund after the commission was paid shows an amount to recover.
    r = client.post(f"{COM}/purchases/{first}/revoke", json={"status": "refunded", "reason": "Fictional"},
                    headers=orders["headers"])
    assert r.status_code == 200, r.get_json()
    bal = client.get(f"{ME}/balances", headers=aff["headers"]).get_json()["data"][0]
    assert (bal["recoveryDueMinor"], bal["earnedMinor"]) == (61250, 61250)
    (conv,) = _conversions(first)
    row = next(c for c in client.get(f"{ADM}/conversions", headers=fin["headers"]).get_json()["data"]
               if c["id"] == conv.id)
    assert (row["currentCommission"]["minor"], row["settled"]["minor"]) == (0, 61250)
    report = client.get(f"{ADM}/report", headers=fin["headers"]).get_json()["data"]
    assert report[0]["recoveryDue"]["minor"] == 61250
