"""Batch D1c: manual payouts, statements, partner-portal isolation.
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


@pytest.fixture()
def admin(client, app):
    return register(client, app, "admin")


@pytest.fixture()
def fin(client, app):
    return register(client, app, "finance_manager")


def _enable_payouts(client, fin, partner_id, admin):
    client.put(f"{COM}/activation", json={"partnerPayouts": True}, headers=fin["headers"])
    client.put(f"{COM}/partners/{partner_id}", json={"payoutEligible": True}, headers=admin["headers"])


def _funded_partner(client, app, admin, fin, amount=100000, **over):
    over.setdefault("minimumPayout", {})
    ids = active_partner(client, app, admin, fin, partnerShareBps=5000, **over)
    recognize(app, make_partner_payment(app, ids, amount_minor=amount))
    _enable_payouts(client, fin, ids["partner_id"], admin)
    return ids


def _propose(client, fin, partner_id, amount=None, currency="KES"):
    body = {"partyType": "partner", "partyId": partner_id, "currency": currency}
    if amount is not None:
        body["amountMinor"] = amount
    return client.post(f"{FIN}/payouts", json=body, headers=fin["headers"])


def _act(client, user, payout_id, action, body=None):
    return client.post(f"{FIN}/payouts/{payout_id}/{action}", json=body or {}, headers=user["headers"])


def _bal(client, fin, partner_id, currency="KES"):
    rows = client.get(f"{FIN}/partners/{partner_id}/balances", headers=fin["headers"]).get_json()["data"]
    return next(r for r in rows if r["currency"] == currency)


def _complete(client, fin, payout_id, ref="BANK-FICT-001", **over):
    body = {"externalReference": ref, "paidOn": "2026-12-01", "paymentMethod": "Bank transfer", "confirmed": True}
    body.update(over)
    return _act(client, fin, payout_id, "complete", body)


def test_payouts_are_switched_off_by_default(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    recognize(app, make_partner_payment(app, ids, amount_minor=1000))
    res = _propose(client, fin, ids["partner_id"])
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "feature_disabled"
    client.put(f"{COM}/activation", json={"partnerPayouts": True}, headers=fin["headers"])
    res = _propose(client, fin, ids["partner_id"])
    assert res.get_json()["error"]["code"] == "not_payout_eligible"


def test_full_payout_workflow_reserves_completes_and_reconciles(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    res = _propose(client, fin, ids["partner_id"])
    assert res.status_code == 201
    payout = res.get_json()["data"]
    assert payout["amount"]["minor"] == 50000 and payout["status"] == "proposed"
    assert _bal(client, fin, ids["partner_id"])["reservedMinor"] == 0  # not reserved until approved
    assert _act(client, fin, payout["id"], "approve").status_code == 200
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["reservedMinor"], bal["eligibleMinor"], bal["outstandingMinor"]) == (50000, 0, 50000)
    # Completion needs evidence and explicit confirmation.
    assert _complete(client, fin, payout["id"], ref="").status_code == 422
    assert _complete(client, fin, payout["id"], confirmed=False).status_code == 422
    assert _complete(client, fin, payout["id"], paidOn="2999-01-01").status_code == 422
    assert _complete(client, fin, payout["id"]).status_code == 200
    assert _complete(client, fin, payout["id"]).status_code == 200  # replay: no second entry
    bal = _bal(client, fin, ids["partner_id"])
    assert (bal["reservedMinor"], bal["paidMinor"], bal["outstandingMinor"]) == (0, 50000, 0)
    assert _act(client, fin, payout["id"], "reconcile", {"note": ""}).status_code == 422
    res = _act(client, fin, payout["id"], "reconcile", {"note": "Matched fictional bank line 12"})
    assert res.get_json()["data"]["reconciledAt"]
    # A completed payout can't be cancelled or completed again with another reference.
    assert _act(client, fin, payout["id"], "cancel", {"reason": "x"}).status_code == 409
    assert _complete(client, fin, payout["id"], ref="OTHER").status_code == 409


def test_overpayment_and_minimum_are_refused(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin, minimumPayout={"KES": "600.00"})
    assert _propose(client, fin, ids["partner_id"], 50001).get_json()["error"]["code"] == "exceeds_eligible"
    assert _propose(client, fin, ids["partner_id"], 59999).status_code == 422
    assert _propose(client, fin, ids["partner_id"], 1000).get_json()["error"]["code"] == "below_minimum"
    assert _propose(client, fin, ids["partner_id"], 0).status_code == 422
    assert _propose(client, fin, ids["partner_id"], 1000, currency="USD").status_code == 422  # nothing in USD


def test_one_open_payout_per_party_and_currency(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    assert _propose(client, fin, ids["partner_id"], 10000).status_code == 201
    res = _propose(client, fin, ids["partner_id"], 10000)
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "payout_already_open"
    listed = client.get(f"{FIN}/payouts?party_type=partner&party_id={ids['partner_id']}&currency=KES",
                        headers=fin["headers"]).get_json()["data"]
    assert len(listed) == 1 and listed[0]["partyName"]
    assert client.get(f"{FIN}/payouts?party_id={ids['partner_id']}&currency=USD",
                      headers=fin["headers"]).get_json()["data"] == []


def test_concurrent_proposals_reserve_once(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    results = []

    def go():
        with app.test_client() as c:
            results.append(c.post(f"{FIN}/payouts", json={"partyType": "partner", "partyId": ids["partner_id"],
                                                          "currency": "KES"}, headers=fin["headers"]).status_code)

    threads = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results).count(201) == 1 and all(r in (201, 409) for r in results)


def test_refund_after_proposal_blocks_approval(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    payout = _propose(client, fin, ids["partner_id"]).get_json()["data"]
    from app.models.finance import PartnerSale

    with app.app_context():
        sale_id = PartnerSale.query.filter_by(partner_id=ids["partner_id"]).one().id
    client.post(f"{FIN}/sales/{sale_id}/adjustments", json={"kind": "refund", "amountMinor": 20000,
                                                             "externalReference": "rf-x"}, headers=fin["headers"])
    res = _act(client, fin, payout["id"], "approve")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "exceeds_eligible"
    assert _act(client, fin, payout["id"], "reject", {"reason": "Balance changed"}).status_code == 200
    assert _propose(client, fin, ids["partner_id"]).get_json()["data"]["amount"]["minor"] == 40000


def test_cancel_and_fail_release_the_reservation(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    for action in ("cancel", "fail"):
        payout = _propose(client, fin, ids["partner_id"], 20000).get_json()["data"]
        _act(client, fin, payout["id"], "approve")
        assert _bal(client, fin, ids["partner_id"])["reservedMinor"] == 20000
        assert _act(client, fin, payout["id"], action, {}).status_code == 422  # reason required
        assert _act(client, fin, payout["id"], action, {"reason": "Fictional bank rejection"}).status_code == 200
        bal = _bal(client, fin, ids["partner_id"])
        assert (bal["reservedMinor"], bal["eligibleMinor"]) == (0, 50000)


def test_duplicate_external_reference_is_refused(client, app, admin, fin):
    a = _funded_partner(client, app, admin, fin)
    b = _funded_partner(client, app, admin, fin)
    for ids in (a, b):
        p = _propose(client, fin, ids["partner_id"]).get_json()["data"]
        _act(client, fin, p["id"], "approve")
        ids["payout"] = p["id"]
    assert _complete(client, fin, a["payout"], ref="BANK-DUP").status_code == 200
    res = _complete(client, fin, b["payout"], ref="BANK-DUP")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "duplicate_reference"
    assert _bal(client, fin, b["partner_id"])["reservedMinor"] == 50000  # nothing half-recorded


def test_payout_permissions_and_separate_approver(client, app, admin, fin):
    ids = _funded_partner(client, app, admin, fin)
    assert _propose(client, admin, ids["partner_id"]).status_code == 403  # finance.view only
    payout = _propose(client, fin, ids["partner_id"]).get_json()["data"]
    assert _act(client, admin, payout["id"], "approve").status_code == 403
    app.config["FINANCE_REQUIRE_SEPARATE_APPROVER"] = True
    try:
        res = _act(client, fin, payout["id"], "approve")
        assert res.status_code == 403
        assert _act(client, register(client, app, "finance_manager"), payout["id"], "approve").status_code == 200
    finally:
        app.config["FINANCE_REQUIRE_SEPARATE_APPROVER"] = False


def _past_entry(app, partner_id, amount, when, key, entry_type="manual_adjustment"):
    from app.extensions import db
    from app.models.finance import LedgerEntry

    with app.app_context():
        db.session.add(LedgerEntry(party_type="partner", party_id=partner_id, currency="KES", entry_type=entry_type,
                                   amount_minor=amount, reserved_minor=0, idempotency_key=key, source="staff",
                                   memo="Fictional historical entry", effective_at=when, created_at=when))
        db.session.commit()


def test_statement_is_reproducible_and_finalized_snapshot_is_immutable(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    pid = ids["partner_id"]
    utc = dt.timezone.utc
    _past_entry(app, pid, 7000, dt.datetime(2026, 9, 20, tzinfo=utc), "hist-1")
    _past_entry(app, pid, 3000, dt.datetime(2026, 10, 5, tzinfo=utc), "hist-2")
    _past_entry(app, pid, -1000, dt.datetime(2026, 10, 31, 23, 59, tzinfo=utc), "hist-3")
    q = f"{FIN}/statements/preview?party_type=partner&party_id={pid}&currency=KES&period=2026-10"
    preview = client.get(q, headers=fin["headers"]).get_json()["data"]
    st = preview["statement"]
    assert preview["finalized"] is False
    assert (st["openingBalanceMinor"], st["manualAdjustmentsMinor"], st["closingBalanceMinor"]) == (7000, 2000, 9000)
    assert len(st["lines"]) == 2 and "buyer@example.test" not in str(st)
    res = client.post(f"{FIN}/statements/finalize", json={"partyType": "partner", "partyId": pid, "currency": "KES",
                                                         "period": "2026-10"}, headers=fin["headers"])
    assert res.status_code == 201
    # Later activity never changes October.
    recognize(app, make_partner_payment(app, ids, amount_minor=5000))
    again = client.get(q, headers=fin["headers"]).get_json()["data"]
    assert again["finalized"] is True and again["statement"] == st
    from app.services.statements import compute_statement

    with app.app_context():
        assert compute_statement("partner", pid, "KES", "2026-10") == st
    assert client.post(f"{FIN}/statements/finalize", json={"partyType": "partner", "partyId": pid,
                                                          "currency": "KES", "period": "2026-10"},
                       headers=fin["headers"]).status_code == 200  # idempotent
    res = client.post(f"{FIN}/statements/finalize", json={"partyType": "partner", "partyId": pid, "currency": "KES",
                                                         "period": "2999-01"}, headers=fin["headers"])
    assert res.status_code == 409
    from app.extensions import db

    with app.app_context():
        with pytest.raises(DBAPIError):
            db.session.execute(text("UPDATE financial_statements SET snapshot = '{}'"))
            db.session.commit()
        db.session.rollback()
    csv_text = client.get(q + "&format=csv", headers=fin["headers"]).get_data(as_text=True)
    assert '"Closing balance (KES, minor units)",9000' in csv_text


def test_statement_csv_neutralises_formulas():
    from app.services.statements import _safe_cell

    for value in ("=HYPERLINK(1)", "+1", "-2+3", "@SUM(A1)"):
        assert _safe_cell(value).startswith("'")
    assert _safe_cell("Normal memo") == "Normal memo"


def test_statement_period_uses_reporting_timezone(client, app, admin, fin):
    ids = active_partner(client, app, admin, fin)
    # 2026-10-31 22:30 UTC is already 1 November in Nairobi (UTC+3).
    _past_entry(app, ids["partner_id"], 500, dt.datetime(2026, 10, 31, 22, 30, tzinfo=dt.timezone.utc), "tz-1")
    from app.services.statements import compute_statement

    with app.app_context():
        assert compute_statement("partner", ids["partner_id"], "KES", "2026-10")["closingBalanceMinor"] == 500
        app.config["COMMERCE_REPORTING_TIMEZONE"] = "Africa/Nairobi"
        try:
            oct_ = compute_statement("partner", ids["partner_id"], "KES", "2026-10")
            nov = compute_statement("partner", ids["partner_id"], "KES", "2026-11")
            assert (oct_["closingBalanceMinor"], nov["openingBalanceMinor"], nov["manualAdjustmentsMinor"]) == (0, 0, 500)
        finally:
            app.config["COMMERCE_REPORTING_TIMEZONE"] = "UTC"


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


def test_partner_sees_only_finalized_statements_and_own_payouts(client, app, admin, fin):
    a = _funded_partner(client, app, admin, fin)
    viewer = register(client, app)
    client.post(f"{COM}/partners/{a['partner_id']}/members", json={"email": viewer["email"], "role": "owner"},
                headers=admin["headers"])
    _past_entry(app, a["partner_id"], 100, dt.datetime(2026, 10, 2, tzinfo=dt.timezone.utc), "own-1")
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/statements", headers=viewer["headers"]).get_json()["data"] == []
    sid = client.post(f"{FIN}/statements/finalize", json={"partyType": "partner", "partyId": a["partner_id"],
                                                         "currency": "KES", "period": "2026-10"},
                      headers=fin["headers"]).get_json()["data"]["id"]
    rows = client.get(f"{PORTAL}/partners/{a['partner_id']}/statements", headers=viewer["headers"]).get_json()["data"]
    assert [r["id"] for r in rows] == [sid]
    b = _funded_partner(client, app, admin, fin)
    other = client.post(f"{FIN}/statements/finalize", json={"partyType": "partner", "partyId": b["partner_id"],
                                                           "currency": "KES", "period": "2026-10"},
                        headers=fin["headers"]).get_json()["data"]["id"]
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/statements/{other}",
                      headers=viewer["headers"]).status_code == 404
    payout = _propose(client, fin, b["partner_id"]).get_json()["data"]
    assert client.get(f"{PORTAL}/partners/{a['partner_id']}/payouts", headers=viewer["headers"]).get_json()["data"] == []
    del payout
