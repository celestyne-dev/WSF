"""Batch D1b: revenue recognition, allocation, rounding, reconciliation,
refunds, chargebacks, manual adjustments and append-only guarantees.
Every partner, agreement and amount is fictional."""
import datetime as dt

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.batch_d_helpers import active_partner, make_partner_payment, recognize, register

FIN = "/api/v1/admin/finance"
COM = "/api/v1/admin/commerce"


@pytest.fixture()
def admin(client, app):
    return register(client, app, "admin")


@pytest.fixture()
def fin(client, app):
    return register(client, app, "finance_manager")


def _sale(client, fin, sale_id):
    return client.get(f"{FIN}/sales/{sale_id}", headers=fin["headers"]).get_json()["data"]


def _balance(client, fin, partner_id, currency="KES"):
    rows = client.get(f"{FIN}/partners/{partner_id}/balances", headers=fin["headers"]).get_json()["data"]
    return next(r for r in rows if r["currency"] == currency)


def _post(client, fin, sale_id, action, body):
    return client.post(f"{FIN}/sales/{sale_id}/{action}", json=body, headers=fin["headers"])


def test_allocation_rounding_gives_remainder_to_wsf(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=3333)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=100001))
    sale = _sale(client, fin, sale_id)
    # floor(100001 * 3333 / 10000) = 33330 (33330.3333 rounded down); WSF keeps the rest.
    assert sale["partnerShareAtSale"]["minor"] == 33330
    assert sale["wsfShareAtSale"]["minor"] == 100001 - 33330
    assert sale["partnerEarnings"]["minor"] == 33330
    assert sale["terms"]["partnerShareBps"] == 3333 and sale["terms"]["version"] == 1


def test_charged_must_equal_list_minus_discount(client, app, admin, fin):
    from app.utils.responses import ApiError

    ids = active_partner(client, app, admin, fin)
    pid = make_partner_payment(app, ids, amount_minor=1000, list_price=2000, discount=500)
    with pytest.raises(ApiError):
        recognize(app, pid)


def test_duplicate_recognition_creates_one_sale_and_one_entry(client, app, admin, fin):
    from app.models.finance import LedgerEntry, PartnerSale

    ids = active_partner(client, app, admin, fin)
    pid = make_partner_payment(app, ids, amount_minor=250000)
    first, second = recognize(app, pid), recognize(app, pid)
    assert first == second
    with app.app_context():
        assert PartnerSale.query.count() == 1
        assert LedgerEntry.query.filter_by(entry_type="sale_allocation").count() == 1


def test_agreement_amendment_never_changes_past_sales(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=6000)
    old_sale = recognize(app, make_partner_payment(app, ids, amount_minor=100000))
    v2 = client.post(f"{COM}/agreements/{ids['agreement_id']}/new-version", headers=admin["headers"]).get_json()["data"]
    client.put(f"{COM}/agreements/{v2['id']}", json={"partnerShareBps": 4000}, headers=admin["headers"])
    for action in ("approve", "activate"):
        assert client.post(f"{COM}/agreements/{v2['id']}/{action}", headers=fin["headers"]).status_code == 200
    new_ids = dict(ids, agreement_id=v2["id"])
    new_sale = recognize(app, make_partner_payment(app, new_ids, amount_minor=100000))
    a, b = _sale(client, fin, old_sale), _sale(client, fin, new_sale)
    assert (a["agreementVersion"], a["partnerEarnings"]["minor"]) == (1, 60000)
    assert (b["agreementVersion"], b["partnerEarnings"]["minor"]) == (2, 40000)


def test_kes_and_usd_balances_are_separate(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000)
    recognize(app, make_partner_payment(app, ids, amount_minor=250000, currency="KES"))
    recognize(app, make_partner_payment(app, ids, amount_minor=1999, currency="USD"))
    kes, usd = _balance(client, fin, ids["partner_id"], "KES"), _balance(client, fin, ids["partner_id"], "USD")
    assert (kes["grossSalesMinor"], kes["outstandingMinor"]) == (250000, 125000)
    assert (usd["grossSalesMinor"], usd["outstandingMinor"]) == (1999, 999)
    assert kes["outstandingFormatted"].startswith("KES") and usd["outstandingFormatted"].startswith("$")


def test_unknown_fee_holds_earnings_until_reconciled(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=7000, deductions=["processing_fee"])
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=100000, fees=None))
    sale = _sale(client, fin, sale_id)
    assert sale["feeStatus"] == "unknown" and sale["fee"] is None  # unknown, never zero
    bal = _balance(client, fin, ids["partner_id"])
    assert (bal["pendingMinor"], bal["eligibleMinor"]) == (70000, 0)
    assert _post(client, fin, sale_id, "fee", {"amountMinor": 2900}).status_code == 200
    sale = _sale(client, fin, sale_id)
    # floor((100000 - 2900) * 0.7) = 67970
    assert sale["feeStatus"] == "reconciled" and sale["partnerEarnings"]["minor"] == 67970
    bal = _balance(client, fin, ids["partner_id"])
    assert (bal["pendingMinor"], bal["eligibleMinor"], bal["deductionAdjustmentsMinor"]) == (0, 67970, -2030)
    assert _post(client, fin, sale_id, "fee", {"amountMinor": 1}).status_code == 409


def test_known_fee_is_deducted_at_sale_and_undeductible_fee_is_ignored(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, deductions=["processing_fee"])
    sale = _sale(client, fin, recognize(app, make_partner_payment(app, ids, amount_minor=10000, fees=150)))
    assert sale["feeStatus"] == "reconciled" and sale["partnerEarnings"]["minor"] == 4925
    ids2 = active_partner(client, app, admin, fin, partnerShareBps=5000)
    sale2 = _sale(client, fin, recognize(app, make_partner_payment(app, ids2, amount_minor=10000, fees=150)))
    assert sale2["feeStatus"] == "not_deducted" and sale2["partnerEarnings"]["minor"] == 5000
    assert _post(client, fin, sale2["id"], "fee", {"amountMinor": 150}).status_code == 409


def test_tax_deduction_is_never_computed_only_recorded(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, deductions=["tax"])
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=11600))
    assert _sale(client, fin, sale_id)["taxStatus"] == "unknown"
    assert _balance(client, fin, ids["partner_id"])["eligibleMinor"] == 0
    assert _post(client, fin, sale_id, "tax", {"amountMinor": 1600}).status_code == 200
    assert _sale(client, fin, sale_id)["partnerEarnings"]["minor"] == 5000


def test_partial_refunds_are_cumulative_and_exact(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=3333)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    assert _sale(client, fin, sale_id)["partnerEarnings"]["minor"] == 333
    for n, amount in enumerate((1, 1, 998)):
        assert _post(client, fin, sale_id, "adjustments",
                     {"kind": "refund", "amountMinor": amount, "externalReference": f"rf-{n}"}).status_code == 200
    sale = _sale(client, fin, sale_id)
    assert sale["partnerEarnings"]["minor"] == 0 and sale["refundable"]["minor"] == 0
    assert sum(e["amount"]["minor"] for e in sale["entries"]) == 0


def test_refund_limits_and_replays(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=6000)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=5000))
    body = {"kind": "refund", "amountMinor": 2000, "externalReference": "re_fict_1", "reason": "Fictional"}
    assert _post(client, fin, sale_id, "adjustments", body).status_code == 200
    assert _post(client, fin, sale_id, "adjustments", body).status_code == 200  # replay: no second refund
    assert _sale(client, fin, sale_id)["refundable"]["minor"] == 3000
    res = _post(client, fin, sale_id, "adjustments", dict(body, externalReference="re_fict_2", amountMinor=3001))
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "exceeds_refundable"
    assert _post(client, fin, sale_id, "adjustments", dict(body, amountMinor=0, externalReference="x")).status_code == 422
    assert _post(client, fin, sale_id, "adjustments", dict(body, externalReference="")).status_code == 422
    # base 5000 * 60 % = 3000; refund 2000/5000 reverses 1200 -> 1800
    assert _sale(client, fin, sale_id)["partnerEarnings"]["minor"] == 1800


def test_refund_before_sale_exists_is_refused_then_works(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    assert _post(client, fin, 999999, "adjustments",
                 {"kind": "refund", "amountMinor": 10, "externalReference": "early"}).status_code == 404
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    assert _post(client, fin, sale_id, "adjustments",
                 {"kind": "refund", "amountMinor": 10, "externalReference": "early"}).status_code == 200


@pytest.mark.parametrize("rule,expected", [("pro_rata", 3000), ("wsf", 5000), ("partner", 1000)])
def test_refund_liability_rules(client, app, admin, fin, rule, expected):
    ids = active_partner(client, app, admin, fin, partnerShareBps=6000, refundResponsibility=rule)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=10000))  # partner base 6000
    _post(client, fin, sale_id, "adjustments", {"kind": "refund", "amountMinor": 5000, "externalReference": "r"})
    # pro_rata: 6000 - 6000*5000/10000; wsf absorbs its 4000 first: 6000 - 1000;
    # partner absorbs the 5000 from its own 6000 first: 6000 - 5000.
    assert _sale(client, fin, sale_id)["partnerEarnings"]["minor"] == expected


def test_chargeback_open_won_and_lost(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=8000))
    assert _post(client, fin, sale_id, "adjustments",
                 {"kind": "chargeback", "amountMinor": 8000, "externalReference": "dp_1"}).status_code == 200
    bal = _balance(client, fin, ids["partner_id"])
    assert (bal["disputedMinor"], bal["outstandingMinor"], bal["eligibleMinor"]) == (8000, 0, 0)
    assert _post(client, fin, sale_id, "adjustments",
                 {"kind": "chargeback", "amountMinor": 1, "externalReference": "dp_2"}).status_code == 409
    assert _post(client, fin, sale_id, "dispute", {"outcome": "won"}).status_code == 200
    sale = _sale(client, fin, sale_id)
    assert sale["partnerEarnings"]["minor"] == 4000 and sale["disputeStatus"] == "won"
    assert any(e["entryType"] == "chargeback_reversal" for e in sale["entries"])
    assert _post(client, fin, sale_id, "dispute", {"outcome": "lost"}).status_code == 409

    sale2 = recognize(app, make_partner_payment(app, ids, amount_minor=8000))
    _post(client, fin, sale2, "adjustments", {"kind": "chargeback", "amountMinor": 8000, "externalReference": "dp_3"})
    assert _post(client, fin, sale2, "dispute", {"outcome": "lost"}).status_code == 200
    assert _sale(client, fin, sale2)["partnerEarnings"]["minor"] == 0


def test_holding_period_keeps_earnings_pending(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, holdingDays=30)
    now = dt.datetime.now(dt.timezone.utc)
    recognize(app, make_partner_payment(app, ids, amount_minor=2000, paid_at=now))
    recognize(app, make_partner_payment(app, ids, amount_minor=4000, paid_at=now - dt.timedelta(days=31)))
    bal = _balance(client, fin, ids["partner_id"])
    assert (bal["pendingMinor"], bal["eligibleMinor"], bal["outstandingMinor"]) == (1000, 2000, 3000)


def test_manual_adjustment_reversal_and_negative_balance(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    body = {"partyType": "partner", "partyId": ids["partner_id"], "currency": "KES", "amountMinor": -5000,
            "reason": "Fictional overpayment correction", "idempotencyKey": "adj-1"}
    res = client.post(f"{FIN}/adjustments", json=body, headers=fin["headers"])
    assert res.status_code == 201
    entry = res.get_json()["data"]
    again = client.post(f"{FIN}/adjustments", json=body, headers=fin["headers"]).get_json()["data"]
    assert again["id"] == entry["id"]  # double submit: one entry
    assert client.post(f"{FIN}/adjustments", json=dict(body, amountMinor=-1), headers=fin["headers"]).status_code == 409
    assert client.post(f"{FIN}/adjustments", json=dict(body, reason=" ", idempotencyKey="x"),
                       headers=fin["headers"]).status_code == 422
    bal = _balance(client, fin, ids["partner_id"])
    assert (bal["eligibleMinor"], bal["negativeBalanceMinor"]) == (0, -5000)
    rev = client.post(f"{FIN}/ledger/{entry['id']}/reverse", json={"reason": "Entered in error"}, headers=fin["headers"])
    assert rev.status_code == 201 and rev.get_json()["data"]["amount"]["minor"] == 5000
    rev2 = client.post(f"{FIN}/ledger/{entry['id']}/reverse", json={"reason": "again"}, headers=fin["headers"])
    assert rev2.get_json()["data"]["id"] == rev.get_json()["data"]["id"]
    assert _balance(client, fin, ids["partner_id"])["negativeBalanceMinor"] == 0


def test_ledger_and_sales_are_append_only_in_the_database(client, app, admin, fin):
    from app.extensions import db
    from app.models.finance import LedgerEntry, PartnerSale

    ids = active_partner(client, app, admin, fin)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    with app.app_context():
        entry_id = LedgerEntry.query.first().id
        for sql in (f"UPDATE ledger_entries SET amount_minor = 1 WHERE id = {entry_id}",
                    f"DELETE FROM ledger_entries WHERE id = {entry_id}",
                    f"UPDATE partner_sales SET charged_minor = 1, list_price_minor = 1 WHERE id = {sale_id}",
                    f"UPDATE partner_sales SET terms_snapshot = '{{}}' WHERE id = {sale_id}",
                    f"DELETE FROM partner_sales WHERE id = {sale_id}"):
            with pytest.raises(DBAPIError):
                db.session.execute(text(sql))
                db.session.commit()
            db.session.rollback()
        # The reconciliation columns stay writable (through the service).
        db.session.execute(text(f"UPDATE partner_sales SET dispute_status = 'none' WHERE id = {sale_id}"))
        db.session.commit()
        assert db.session.get(PartnerSale, sale_id).charged_minor == 1000


def test_account_deletion_detaches_author_without_breaking_append_only(client, app, admin, fin):
    from app.extensions import db
    from app.models.finance import LedgerEntry
    from app.models.user import User

    ids = active_partner(client, app, admin, fin)
    client.post(f"{FIN}/adjustments", json={"partyType": "partner", "partyId": ids["partner_id"], "currency": "KES",
                                            "amountMinor": 100, "reason": "Fictional", "idempotencyKey": "k"},
                headers=fin["headers"])
    with app.app_context():
        db.session.execute(text("UPDATE ledger_entries SET created_by_id = NULL"))
        db.session.commit()
        assert LedgerEntry.query.filter_by(entry_type="manual_adjustment").one().created_by_id is None
        assert db.session.get(User, fin["id"]) is not None


def test_finance_permissions(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    sale_id = recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    editor = register(client, app, "editor")
    assert client.get(f"{FIN}/sales", headers=editor["headers"]).status_code == 403
    assert client.get(f"{FIN}/sales", headers=admin["headers"]).status_code == 200  # finance.view
    assert _post(client, admin, sale_id, "adjustments",
                 {"kind": "refund", "amountMinor": 1, "externalReference": "x"}).status_code == 403
    assert client.post(f"{FIN}/adjustments", json={}, headers=admin["headers"]).status_code == 403
    listing = client.get(f"{FIN}/sales", headers=fin["headers"]).get_json()
    assert listing["meta"]["total"] == 1 and "buyer@example.test" not in str(listing)
