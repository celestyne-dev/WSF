"""Batch D1c (simplified): manual settlement records, recoveries after a
refund, duplicate protection and partner-portal isolation.
Fictional partners, references and amounts only."""
import datetime as dt
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.batch_d_helpers import active_partner, make_partner_payment, recognize, register

FIN = "/api/v1/admin/finance"
COM = "/api/v1/admin/commerce"
PORTAL = "/api/v1/partner"
TODAY = dt.date.today().isoformat()


@pytest.fixture()
def admin(client, app):
    return register(client, app, "admin")


@pytest.fixture()
def fin(client, app):
    return register(client, app, "finance_manager")


def _enable(client, fin, partner_id, admin):
    client.put(f"{COM}/activation", json={"partnerPayouts": True}, headers=fin["headers"])
    client.put(f"{COM}/partners/{partner_id}", json={"payoutEligible": True}, headers=admin["headers"])


def _funded_partner(client, app, admin, fin, amount=100000, **over):
    over.setdefault("minimumPayout", {})
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, **over)
    ids["sale_id"] = recognize(app, make_partner_payment(app, ids, amount_minor=amount))
    _enable(client, fin, ids["partner_id"], admin)
    return ids


def _preview(client, user, partner_id, currency="KES", party_type="partner"):
    return client.get(f"{FIN}/settlements/preview?party_type={party_type}&party_id={partner_id}&currency={currency}",
                      headers=user["headers"])


def _record(client, user, partner_id, ref="BANK-FICT-001", currency="KES", party_type="partner", **over):
    body = {"partyType": party_type, "partyId": partner_id, "currency": currency, "externalReference": ref,
            "paidOn": TODAY, "paymentMethod": "Bank transfer", "confirmed": True}
    body.update(over)
    return client.post(f"{FIN}/settlements", json=body, headers=user["headers"])


def _bal(client, fin, partner_id, currency="KES"):
    rows = client.get(f"{FIN}/partners/{partner_id}/balances", headers=fin["headers"]).get_json()["data"]
    return next(r for r in rows if r["currency"] == currency)


def _refund(client, fin, sale_id, amount, ref):
    return client.post(f"{FIN}/sales/{sale_id}/adjustments",
                       json={"kind": "refund", "amountMinor": amount, "externalReference": ref},
                       headers=fin["headers"])


def test_settlements_are_switched_off_by_default(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    res = _record(client, fin, ids["partner_id"])
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "feature_disabled"
    assert "switched off" in _preview(client, fin, ids["partner_id"]).get_json()["data"]["blockedReason"]
    client.put(f"{COM}/activation", json={"partnerPayouts": True}, headers=fin["headers"])
    assert _record(client, fin, ids["partner_id"]).get_json()["error"]["code"] == "not_payout_eligible"


def test_one_step_settlement_records_reference_date_and_administrator(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    preview = _preview(client, fin, ids["partner_id"]).get_json()["data"]
    assert (preview["kind"], preview["amountMinor"]) == ("settlement", 50000)
    assert [i["id"] for i in preview["items"]] == [ids["sale_id"]]
    # Evidence and explicit confirmation are required.
    assert _record(client, fin, ids["partner_id"], ref="").status_code == 422
    assert _record(client, fin, ids["partner_id"], confirmed=False).status_code == 422
    assert _record(client, fin, ids["partner_id"], paidOn="2999-01-01").status_code == 422
    assert _record(client, fin, ids["partner_id"], paidOn="yesterday").status_code == 422
    res = _record(client, fin, ids["partner_id"])
    assert res.status_code == 201
    rec = res.get_json()["data"]
    assert (rec["kind"], rec["amount"]["minor"], rec["externalReference"]) == ("settlement", 50000, "BANK-FICT-001")
    assert rec["paidOn"] == TODAY and rec["recordedBy"] and rec["recordedAt"]
    assert rec["items"] == [{"type": "partner_sale", "id": ids["sale_id"], "reference": rec["items"][0]["reference"],
                             "amountMinor": 50000}]
    # Replaying the same request returns the same record (double click).
    again = _record(client, fin, ids["partner_id"])
    assert again.status_code == 200 and again.get_json()["data"]["id"] == rec["id"]
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["earnedMinor"], bal["settledMinor"], bal["outstandingMinor"], bal["payableNowMinor"]) == \
        (50000, 50000, 0, 0)
    # Nothing left: a second payment can't be recorded for the same sales.
    res = _record(client, fin, ids["partner_id"], ref="BANK-FICT-002")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "nothing_to_settle"
    listed = client.get(f"{FIN}/settlements?party_type=partner&party_id={ids['partner_id']}",
                        headers=fin["headers"]).get_json()["data"]
    assert len(listed) == 1 and listed[0]["partyName"]
    sale = client.get(f"{FIN}/sales/{ids['sale_id']}", headers=fin["headers"]).get_json()["data"]
    assert (sale["settled"]["minor"], sale["owed"]["minor"]) == (50000, 0)


def test_minimum_and_currency_separation(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin, minimumPayout={"KES": "600.00"})
    res = _record(client, fin, ids["partner_id"])
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "below_minimum"
    # Nothing in USD: KES earnings are never paid as USD.
    res = _record(client, fin, ids["partner_id"], currency="USD")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "nothing_to_settle"
    assert _record(client, fin, ids["partner_id"], currency="EUR").status_code == 422


def test_amount_changed_since_preview_is_refused(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    assert _preview(client, fin, ids["partner_id"]).get_json()["data"]["amountMinor"] == 50000
    recognize(app, make_partner_payment(app, ids, amount_minor=20000))  # a new sale arrives
    res = _record(client, fin, ids["partner_id"], expectedAmountMinor=50000)
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "amount_changed"
    assert _bal(client, fin, ids["partner_id"])["settledMinor"] == 0  # nothing half-recorded
    assert _record(client, fin, ids["partner_id"], expectedAmountMinor=60000).status_code == 201


def test_concurrent_recordings_settle_once(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    results = []

    def go(n):
        with app.test_client() as c:
            results.append(_record(c, fin, ids["partner_id"], ref=f"BANK-RACE-{n}").status_code)

    threads = [threading.Thread(target=go, args=(n,)) for n in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results).count(201) == 1 and all(r in (201, 409) for r in results)
    assert _bal(client, fin, ids["partner_id"])["settledMinor"] == 50000


def test_held_sales_wait_for_their_holding_period(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, holdingDays=30, minimumPayout={})
    now = dt.datetime.now(dt.timezone.utc)
    recognize(app, make_partner_payment(app, ids, amount_minor=2000, paid_at=now))
    old = recognize(app, make_partner_payment(app, ids, amount_minor=4000, paid_at=now - dt.timedelta(days=31)))
    _enable(client, fin, ids["partner_id"], admin)
    preview = _preview(client, fin, ids["partner_id"]).get_json()["data"]
    assert (preview["amountMinor"], preview["heldMinor"], [i["id"] for i in preview["items"]]) == (2000, 1000, [old])
    assert _record(client, fin, ids["partner_id"]).status_code == 201
    assert (_bal(client, fin, ids["partner_id"])["heldMinor"], _bal(client, fin, ids["partner_id"])["outstandingMinor"]) \
        == (1000, 1000)


def test_refund_after_settlement_flags_a_recovery_and_records_it(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    assert _record(client, fin, ids["partner_id"]).status_code == 201
    # Refunded in the Paystack Dashboard after the partner was paid.
    assert _refund(client, fin, ids["sale_id"], 20000, "re_fict_after").status_code == 200
    sale = client.get(f"{FIN}/sales/{ids['sale_id']}", headers=fin["headers"]).get_json()["data"]
    assert (sale["partnerEarnings"]["minor"], sale["owed"]["minor"], sale["recoveryDue"]) == (40000, -10000, True)
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["recoveryDueMinor"], bal["payableNowMinor"]) == (10000, 0)
    checks = client.get(f"{FIN}/reconciliation", headers=fin["headers"]).get_json()["data"]["counts"]
    assert checks.get("recovery_due") == 1
    preview = _preview(client, fin, ids["partner_id"]).get_json()["data"]
    assert (preview["kind"], preview["amountMinor"]) == ("recovery", 10000)
    # A recovery is recorded even if payments to the partner are switched off.
    client.put(f"{COM}/activation", json={"partnerPayouts": False}, headers=fin["headers"])
    res = _record(client, fin, ids["partner_id"], ref="MPESA-BACK-1", paymentMethod="M-Pesa")
    assert res.status_code == 201 and res.get_json()["data"]["kind"] == "recovery"
    assert res.get_json()["data"]["amount"]["minor"] == 10000
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["recoveryDueMinor"], bal["settledMinor"], bal["outstandingMinor"]) == (0, 40000, 0)
    assert "recovery_due" not in client.get(f"{FIN}/reconciliation", headers=fin["headers"]).get_json()["data"]["counts"]


def test_recovery_due_is_netted_against_new_earnings(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    _record(client, fin, ids["partner_id"])
    _refund(client, fin, ids["sale_id"], 100000, "re_fict_full")  # whole sale refunded: -50000
    new_sale = recognize(app, make_partner_payment(app, ids, amount_minor=160000))  # +80000
    preview = _preview(client, fin, ids["partner_id"]).get_json()["data"]
    assert (preview["kind"], preview["amountMinor"]) == ("settlement", 30000)
    assert sorted((i["id"], i["owedMinor"]) for i in preview["items"]) == \
        sorted([(ids["sale_id"], -50000), (new_sale, 80000)])
    rec = _record(client, fin, ids["partner_id"], ref="BANK-NET-1").get_json()["data"]
    assert rec["amount"]["minor"] == 30000 and len(rec["items"]) == 2
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["outstandingMinor"], bal["recoveryDueMinor"], bal["settledMinor"]) == (0, 0, 80000)


def test_duplicate_external_reference_is_refused(client, app, admin, fin):
    a = _funded_partner(client, app, admin, fin)
    b = _funded_partner(client, app, admin, fin)
    assert _record(client, fin, a["partner_id"], ref="BANK-DUP").status_code == 201
    res = _record(client, fin, b["partner_id"], ref="BANK-DUP")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "duplicate_reference"
    assert _bal(client, fin, b["partner_id"])["settledMinor"] == 0  # nothing half-recorded


def test_settlement_permissions_have_one_finance_role(client, app, admin, fin):
    from app.services.rbac import ROLE_PERMISSIONS

    assert "finance.approve" not in str(ROLE_PERMISSIONS)
    ids = _funded_partner(client, app, admin, fin)
    assert _preview(client, admin, ids["partner_id"]).status_code == 200  # finance.view
    assert _record(client, admin, ids["partner_id"]).status_code == 403
    editor = register(client, app, "editor")
    assert _preview(client, editor, ids["partner_id"]).status_code == 403
    assert client.get(f"{FIN}/settlements/due", headers=editor["headers"]).status_code == 403
    due = client.get(f"{FIN}/settlements/due", headers=admin["headers"]).get_json()["data"]
    assert [(r["partyType"], r["partyId"], r["payableNowMinor"]) for r in due] == [("partner", ids["partner_id"], 50000)]


def test_settlements_are_append_only_in_the_database(client, app, admin, fin):
    from app.extensions import db
    from app.models.finance import Settlement

    ids = _funded_partner(client, app, admin, fin)
    sid = _record(client, fin, ids["partner_id"]).get_json()["data"]["id"]
    with app.app_context():
        for sql in (f"UPDATE settlements SET amount_minor = 1 WHERE id = {sid}",
                    f"UPDATE settlements SET external_reference = 'X' WHERE id = {sid}",
                    f"DELETE FROM settlements WHERE id = {sid}"):
            with pytest.raises(DBAPIError):
                db.session.execute(text(sql))
                db.session.commit()
            db.session.rollback()
        # An account deletion may detach the administrator (SET NULL only).
        db.session.execute(text(f"UPDATE settlements SET recorded_by_id = NULL WHERE id = {sid}"))
        db.session.commit()
        assert db.session.get(Settlement, sid).amount_minor == 50000


def test_provider_settled_sales_are_never_manually_payable(client, app, admin, fin):
    """Paystack split settlement is not available yet: agreements refuse it,
    and a sale that Paystack settled itself could never be paid twice."""
    from app.extensions import db
    from app.models.resource import ResourcePayment

    ids = _funded_partner(client, app, admin, fin)
    res = client.post(f"{COM}/agreements/{ids['agreement_id']}/new-version", headers=admin["headers"])
    draft = res.get_json()["data"]
    res = client.put(f"{COM}/agreements/{draft['id']}", json={"settlementMethod": "paystack_split"},
                     headers=admin["headers"])
    assert res.status_code == 422
    pid = make_partner_payment(app, ids, amount_minor=40000)
    with app.app_context():
        payment = db.session.get(ResourcePayment, pid)
        snap = dict(payment.commercial_snapshot)
        snap["terms"] = dict(snap["terms"], settlementMethod="paystack_split")
        payment.commercial_snapshot = snap
        db.session.commit()
    split_sale = recognize(app, pid)
    preview = _preview(client, fin, ids["partner_id"]).get_json()["data"]
    assert [i["id"] for i in preview["items"]] == [ids["sale_id"]] and preview["amountMinor"] == 50000
    assert split_sale not in [i["id"] for i in preview["items"]]
    assert _bal(client, fin, ids["partner_id"])["earnedMinor"] == 50000


def test_partner_portal_isolation(client, app, admin, fin):
    a = _funded_partner(client, app, admin, fin)
    b = _funded_partner(client, app, admin, fin)
    finance_viewer, editor, outsider = register(client, app), register(client, app), register(client, app)
    client.post(f"{COM}/partners/{a['partner_id']}/members", json={"email": finance_viewer["email"],
                                                                   "role": "finance_viewer"}, headers=admin["headers"])
    client.post(f"{COM}/partners/{a['partner_id']}/members", json={"email": editor["email"], "role": "content_editor"},
                headers=admin["headers"])
    own = client.get(f"{PORTAL}/partners/{a['partner_id']}/balances", headers=finance_viewer["headers"])
    assert own.status_code == 200
    assert next(r for r in own.get_json()["data"] if r["currency"] == "KES")["outstandingMinor"] == 50000
    # Partner A's member can't see partner B (404: existence not revealed).
    assert client.get(f"{PORTAL}/partners/{b['partner_id']}/balances",
                      headers=finance_viewer["headers"]).status_code == 404
    # A content editor has no financial access; an outsider has none at all.
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/balances", headers=editor["headers"]).status_code == 403
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/balances", headers=outsider["headers"]).status_code == 404
    # Partner members hold no WSF finance permission.
    assert client.get(f"{FIN}/sales", headers=finance_viewer["headers"]).status_code == 403
    assert client.get(f"{FIN}/partners/{b['partner_id']}/balances",
                      headers=finance_viewer["headers"]).status_code == 403
    mine = client.get(f"{PORTAL}/partners", headers=finance_viewer["headers"]).get_json()["data"]
    assert [m["partnerId"] for m in mine] == [a["partner_id"]]
    # Removing the membership removes access at once.
    detail = client.get(f"{COM}/partners/{a['partner_id']}", headers=admin["headers"]).get_json()["data"]
    member_id = next(m["id"] for m in detail["members"] if m["email"] == finance_viewer["email"])
    client.delete(f"{COM}/partners/{a['partner_id']}/members/{member_id}", headers=admin["headers"])
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/balances",
                      headers=finance_viewer["headers"]).status_code == 404


def test_partner_sees_only_own_settlements_without_staff_detail(client, app, admin, fin):
    a = _funded_partner(client, app, admin, fin)
    b = _funded_partner(client, app, admin, fin)
    viewer = register(client, app)
    client.post(f"{COM}/partners/{a['partner_id']}/members", json={"email": viewer["email"], "role": "owner"},
                headers=admin["headers"])
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/settlements",
                      headers=viewer["headers"]).get_json()["data"] == []
    _record(client, fin, b["partner_id"], ref="BANK-B")
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/settlements",
                      headers=viewer["headers"]).get_json()["data"] == []
    _record(client, fin, a["partner_id"], ref="BANK-A", note="Internal fictional note")
    rows = client.get(f"{PORTAL}/partners/{a['partner_id']}/settlements", headers=viewer["headers"]).get_json()["data"]
    assert [r["externalReference"] for r in rows] == ["BANK-A"]
    assert "note" not in rows[0] and "recordedBy" not in rows[0] and "items" not in rows[0]
    assert client.get(f"{PORTAL}/partners/{b['partner_id']}/settlements",
                      headers=viewer["headers"]).status_code == 404
