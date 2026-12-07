"""Batch D7: platform commerce report, reconciliation, concurrency and the
commercial activation audit. Paystack and email are mocked; every person,
code, rate and amount is FICTIONAL test data (no real commercial terms)."""
import datetime as dt
import threading
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import register
from tests.test_affiliates_d6a import _affiliate, _buy, _commission, _conversions, _member, _verify
from tests.test_course_purchases import _course
from tests.test_guest_checkout import _enable, _init, _success, sent  # noqa: F401

FIN = "/api/v1/admin/finance"
TODAY = dt.datetime.now(dt.timezone.utc).date()


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


@pytest.fixture(autouse=True)
def _on(app):
    _enable(app)


def _flags(**flags):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    save_activation(flags)
    db.session.commit()


def _report(client, who):
    # A wide window: the mocked provider reports a fixed fictional paid_at.
    res = client.get(f"{FIN}/report?from={(TODAY - dt.timedelta(days=300)).isoformat()}&to={TODAY.isoformat()}",
                     headers=who["headers"])
    assert res.status_code == 200, res.get_json()
    return {c["currency"]: c for c in res.get_json()["data"]["currencies"]}


def _recon(client, who):
    res = client.get(f"{FIN}/reconciliation", headers=who["headers"])
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _sell(client, app, slug, email, **body):
    headers, _ = _member(client, email)
    res, init = _buy(client, slug, headers, **body)
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    _verify(client, app, reference, headers)
    return reference, headers


# --- D7.2 report ------------------------------------------------------------------------------------

def test_report_counts_only_verified_payments_per_currency_and_separates_obligations(client, app, admin, fin, sent):
    from app.extensions import db
    from app.models.resource import ResourcePayment

    _flags(affiliateProgram=True, discountCodes=True)
    aff = _affiliate(client, app, admin, fin, email="d7-aff@example.invalid")
    slug, _ = _course(app)
    client.post("/api/v1/admin/commerce/discounts", json={"code": "FICTD7", "label": "Fictional D7", "kind": "percentage",
                                                          "percentBps": 1000, "status": "enabled", "scope": "all"},
                headers=fin["headers"])
    _sell(client, app, slug, "d7-buyer1@example.invalid", referral=aff["code"])        # 490000, 12.5%
    _sell(client, app, slug, "d7-buyer2@example.invalid", discountCode="FICTD7")       # 441000
    # A pending and a failed checkout never count.
    headers, _ = _member(client, "d7-buyer3@example.invalid")
    pending = _buy(client, slug, headers)[0].get_json()["data"]["reference"]
    failed = _buy(client, slug, headers)[0].get_json()["data"]["reference"]
    _verify(client, app, failed, headers, {**_success(app, failed), "status": "failed"})
    assert ResourcePayment.query.filter_by(reference=pending).one().status == "pending"
    # A USD resource-free check: the USD block stays at zero, never mixed with KES.
    report = _report(client, fin)
    kes, usd = report["KES"], report["USD"]
    assert kes["verifiedPayments"] == 2 and kes["grossMinor"] == 490000 + 441000
    assert kes["byKind"]["wsf_course"]["count"] == 2
    assert kes["discountsMinor"] == 49000 and kes["listPriceMinor"] == 980000
    assert kes["affiliateCommissionsMinor"] == 61250
    assert kes["partnerEarningsMinor"] == 0
    assert kes["wsfRetainedBeforeFeesMinor"] == 931000 - 61250
    assert kes["grossFormatted"].startswith("KES")
    assert usd["grossMinor"] == 0 and usd["verifiedPayments"] == 0
    # Commission is an obligation, not revenue, and stays outstanding until paid.
    assert kes["affiliatesOwedMinor"] == 61250 and kes["settlementsPaidMinor"] == 0
    assert kes["recoveryDueMinor"] == 0
    # A refund lowers net revenue and reverses the commission in the report.
    from app.models.resource import ResourcePurchase
    from app.services.purchase_delivery import revoke_purchase

    payment = ResourcePayment.query.filter(ResourcePayment.affiliate_snapshot.isnot(None),
                                           ResourcePayment.status == "consumed").one()
    revoke_purchase(db.session.get(ResourcePurchase, payment.purchase_id), status="refunded",
                    reason="Fictional refund", actor=db.session.get(__import__("app.models.user", fromlist=["User"]).User,
                                                                    fin["id"]))
    kes = _report(client, fin)["KES"]
    assert kes["refundsMinor"] == 490000 and kes["netRevenueMinor"] == 441000
    assert kes["affiliateCommissionsMinor"] == 0 and kes["wsfRetainedBeforeFeesMinor"] == 441000


def test_report_and_reconciliation_need_finance_view(client, app, admin, fin):
    member, _ = _member(client, "d7-member@example.invalid")
    assert client.get(f"{FIN}/report", headers=member).status_code == 403
    assert client.get(f"{FIN}/reconciliation", headers=member).status_code == 403
    pm = register(client, app, role="partnerships_manager")
    assert client.get(f"{FIN}/report", headers=pm["headers"]).status_code == 403
    assert client.get(f"{FIN}/report", headers=admin["headers"]).status_code == 200
    assert client.get(f"{FIN}/report?from=2027-02-01&to=2027-01-01", headers=fin["headers"]).status_code == 422
    assert client.get(f"{FIN}/report?from=bad", headers=fin["headers"]).status_code == 422


# --- D7.3 reconciliation ------------------------------------------------------------------------------

def test_reconciliation_is_clean_for_normal_sales_and_flags_injected_discrepancies(client, app, admin, fin, sent):
    from app.extensions import db
    from app.models.finance import PartnerSale, Settlement
    from app.models.resource import ResourcePayment

    _flags(affiliateProgram=True)
    aff = _affiliate(client, app, admin, fin, email="d7-aff2@example.invalid")
    slug, _ = _course(app)
    reference, _ = _sell(client, app, slug, "d7-buyer4@example.invalid", referral=aff["code"])
    clean = _recon(client, fin)
    assert clean["issues"] == [] and clean["checkedPayments"] == 1
    # Injected, fictional discrepancies (test database only).
    payment = ResourcePayment.query.filter_by(reference=reference).one()
    stale = ResourcePayment(reference="FICT-STALE-1", amount_subunits=1000, currency="KES",
                            customer_email="d7-stale@example.invalid", status="verified",
                            verified_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2),
                            paid_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2),
                            learning_program_id=payment.learning_program_id)
    db.session.add(stale)
    payment.discount_snapshot = {"currency": "USD", "payableMinor": 1, "discountMinor": 5}
    db.session.commit()
    # A duplicate settlement reference can't even be stored (database unique constraint).
    from sqlalchemy.exc import IntegrityError

    for i in range(2):
        db.session.add(Settlement(kind="settlement", party_type="affiliate", party_id=aff["id"], currency="KES",
                                  amount_minor=100, external_reference="FICT-DUP", paid_on=TODAY, items=[]))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    # A settlement whose items don't add up to its amount is flagged.
    db.session.add(Settlement(kind="settlement", party_type="affiliate", party_id=aff["id"], currency="KES",
                              amount_minor=100, external_reference="FICT-MISMATCH", paid_on=TODAY,
                              items=[{"type": "affiliate_conversion", "id": 1, "amountMinor": 99}]))
    db.session.commit()
    before = (ResourcePayment.query.count(), PartnerSale.query.count(), Settlement.query.count())
    found = _recon(client, fin)
    checks = found["counts"]
    assert checks["verified_without_access"] == 1
    assert checks["incorrect_currency"] == 1 and checks["incorrect_amount"] == 1
    assert checks["discount_redemption"] == 1 and checks["settlement_mismatch"] == 1
    assert all("@" not in str(i) for i in found["issues"])  # no customer emails in the list
    # Read-only: nothing was repaired or added.
    assert (ResourcePayment.query.count(), PartnerSale.query.count(), Settlement.query.count()) == before


# --- concurrency ------------------------------------------------------------------------------------

def test_concurrent_verification_callbacks_recognise_one_sale_and_one_commission(client, app, admin, fin, sent):
    _flags(affiliateProgram=True)
    aff = _affiliate(client, app, admin, fin, email="d7-aff3@example.invalid")
    slug, _ = _course(app)
    headers, _ = _member(client, "d7-buyer5@example.invalid")
    res, _ = _buy(client, slug, headers, referral=aff["code"])
    reference = res.get_json()["data"]["reference"]
    result = _success(app, reference)
    barrier, codes = threading.Barrier(4), []

    def poll():
        local = app.test_client()
        barrier.wait()
        codes.append(local.get(f"/api/v1/resources/payments/{reference}", headers=headers).status_code)

    with patch("app.services.resource_payments.verify_transaction", return_value=result):
        threads = [threading.Thread(target=poll) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
    assert codes.count(200) == 4, codes
    from app.models.resource import ResourcePurchase

    (conversion,) = _conversions(reference)
    assert _commission(conversion) == 61250
    assert ResourcePurchase.query.count() == 1
    assert _recon(client, fin)["issues"] == []


# --- D7.7 commercial activation audit -----------------------------------------------------------------

def test_a_fresh_deployment_opens_no_new_revenue_stream(client, app, admin):
    from app.services.commerce_activation import BLOCKED_IN_CODE, FLAGS, get_activation, is_enabled, save_activation
    from app.extensions import db

    assert get_activation() == {flag: False for flag in FLAGS}
    assert set(FLAGS) >= {"partnerCheckout", "partnerPublishing", "partnerPayouts", "partnerBundles",
                          "affiliatePayouts", "sponsoredDiscounts", "affiliateProgram", "discountCodes", "bundles"}
    # Blocked-in-code capabilities stay off even if someone switches them on.
    save_activation({flag: True for flag in BLOCKED_IN_CODE})
    db.session.commit()
    assert not any(is_enabled(flag) for flag in BLOCKED_IN_CODE)
    # Public settings advertise nothing new while the flags are off.
    save_activation({flag: False for flag in FLAGS})
    db.session.commit()
    data = client.get("/api/v1/checkout/settings").get_json()["data"]
    assert data.get("affiliateProgramEnabled") is False
    # Existing WSF course checkout works with every flag off and no referral or code.
    slug, _ = _course(app)
    headers, _ = _member(client, "d7-plain@example.invalid")
    res, init = _buy(client, slug, headers)
    assert res.status_code == 201 and init.call_args.kwargs["amount_subunits"] == 490000
    # Referral and discount input is refused or ignored, never applied.
    res, _ = _buy(client, slug, headers, referral="FICT-ANY")
    assert res.status_code == 422
    res, _ = _buy(client, slug, headers, discountCode="FICT-ANY")
    assert res.status_code == 422


def test_partner_sale_earnings_are_obligations_not_wsf_revenue(client, app, admin, fin, sent):
    from app.models.finance import PartnerSale
    from tests.batch_d_helpers import active_partner
    from tests.test_partner_checkout_d2 import _slug

    ids = active_partner(client, app, admin, fin, affiliateEligible=True, affiliateCommissionBearer="shared")
    client.put(f"/api/v1/admin/commerce/partners/{ids['partner_id']}", json={"financiallyEligible": True},
               headers=admin["headers"])
    _flags(affiliateProgram=True, partnerCheckout=True)
    aff = _affiliate(client, app, admin, fin, email="d7-aff4@example.invalid", commissionBps=1000,
                     partnerCoursesEligible=True)
    reference, _ = _sell(client, app, _slug(app, ids["program_id"]), "d7-pbuyer@example.invalid", referral=aff["code"])
    sale = PartnerSale.query.filter_by(payment_reference=reference).one()
    charged = sale.charged_minor
    kes = _report(client, fin)["KES"]
    assert kes["byKind"]["partner_course"] == {**kes["byKind"]["partner_course"], "count": 1, "grossMinor": charged}
    assert kes["partnerEarningsMinor"] == sale.partner_share_minor
    assert kes["affiliateCommissionsMinor"] == sale.affiliate_commission_minor
    # WSF keeps exactly its recorded share: partner + WSF + commission = charged.
    assert kes["wsfRetainedBeforeFeesMinor"] == sale.wsf_share_minor
    # Nothing is settled yet, so both obligations are outstanding in full.
    assert kes["partnersOwedMinor"] == sale.partner_share_minor
    assert kes["affiliatesOwedMinor"] == sale.affiliate_commission_minor
    assert _recon(client, fin)["issues"] == []


# --- D7.5 privacy -------------------------------------------------------------------------------------

def test_account_export_includes_own_batch_d_records_but_no_buyer_or_staff_data(client, app, admin, fin, sent):
    from app.extensions import db
    from app.models.affiliates import Affiliate
    from app.models.user import User
    from app.services.account_privacy import build_export

    _flags(affiliateProgram=True)
    aff = _affiliate(client, app, admin, fin, email="d7-aff5@example.invalid")
    db.session.get(Affiliate, aff["id"]).internal_notes = "Fictional staff-only note"
    db.session.commit()
    slug, _ = _course(app)
    reference, _ = _sell(client, app, slug, "d7-buyer6@example.invalid", referral=aff["code"])
    data = build_export(db.session.get(User, aff["user_id"]))
    exported = data["affiliate"]
    assert exported["profile"]["display_name"] == "Fictional Career Coach"
    assert exported["agreements"][0]["commission_bps"] == 1250 and exported["codes"][0]["code"] == aff["code"]
    assert exported["conversions"][0]["commission_minor"] == 61250
    text = str(data)
    assert "Fictional staff-only note" not in text and reference not in text
    assert "d7-buyer6@example.invalid" not in text
    buyer = build_export(User.query.filter_by(email="d7-buyer6@example.invalid").one())
    assert buyer["affiliate"] is None and buyer["partner_memberships"] == []
