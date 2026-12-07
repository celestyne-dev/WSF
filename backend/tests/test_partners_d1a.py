"""Batch D1a: partner records, membership, versioned agreements, activation
switches. All partners and terms are fictional test data."""
import pytest
from sqlalchemy.exc import DBAPIError

from tests.batch_d_helpers import active_partner, full_agreement_body, make_org, make_program, register

BASE = "/api/v1/admin/commerce"


@pytest.fixture()
def admin(client, app):
    return register(client, app, "admin")


@pytest.fixture()
def approver(client, app):
    return register(client, app, "finance_manager")


def _partner(client, admin, org_id, **over):
    body = {"organizationId": org_id, "partnershipModel": "hosted", **over}
    return client.post(f"{BASE}/partners", json=body, headers=admin["headers"])


def test_organization_listing_alone_grants_nothing_and_partner_starts_as_inquiry(client, app, admin):
    org_id = make_org(app)
    assert client.get(f"{BASE}/partners", headers=admin["headers"]).get_json()["data"] == []
    res = _partner(client, admin, org_id)
    assert res.status_code == 201
    data = res.get_json()["data"]
    assert data["status"] == "inquiry" and data["contractStatus"] == "none"
    assert data["financiallyEligible"] is False and data["payoutEligible"] is False
    # One partner record per organization.
    assert _partner(client, admin, org_id).status_code == 409


def test_partner_fields_are_allowlisted_and_validated(client, app, admin):
    org_id = make_org(app)
    assert _partner(client, admin, org_id, status="active").status_code == 422  # no mass assignment
    assert _partner(client, admin, org_id, partnershipModel="reseller").status_code == 422
    assert _partner(client, admin, org_id, currencies=["EUR"]).status_code == 422
    res = _partner(client, admin, org_id, currencies=["kes", "USD"], primaryContactEmail="lead@example.test")
    assert res.status_code == 201 and res.get_json()["data"]["currencies"] == ["KES", "USD"]


def test_partner_lifecycle_transitions(client, app, admin):
    pid = _partner(client, admin, make_org(app)).get_json()["data"]["id"]

    def move(status, reason=None):
        return client.post(f"{BASE}/partners/{pid}/status", json={"status": status, "reason": reason},
                           headers=admin["headers"])

    assert move("active").status_code == 409  # cannot skip review
    for status in ("applied", "under_review", "approved", "active"):
        assert move(status).status_code == 200
    assert move("suspended").status_code == 422  # reason required
    assert move("suspended", "Fictional audit").status_code == 200
    assert move("active").status_code == 200
    assert move("terminated", "Fictional end").status_code == 200
    assert move("active").status_code == 409
    assert move("archived", "Kept for history").status_code == 200


def test_permissions(client, app, admin):
    nobody = register(client, app)
    editor = register(client, app, "editor")
    org_id = make_org(app)
    for user in (nobody, editor):
        assert client.get(f"{BASE}/partners", headers=user["headers"]).status_code == 403
        assert _partner(client, user, org_id).status_code == 403
        assert client.put(f"{BASE}/activation", json={"partnerCheckout": True},
                          headers=user["headers"]).status_code == 403
    # An admin manages partners but cannot approve terms or flip switches.
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    aid = client.post(f"{BASE}/partners/{pid}/agreements", json=full_agreement_body([]),
                      headers=admin["headers"]).get_json()["data"]["id"]
    assert client.post(f"{BASE}/agreements/{aid}/approve", headers=admin["headers"]).status_code == 403
    assert client.put(f"{BASE}/activation", json={"partnerCheckout": True},
                      headers=admin["headers"]).status_code == 403


def test_incomplete_agreement_cannot_be_approved_and_no_default_share_exists(client, app, admin, approver):
    org_id = make_org(app)
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    res = client.post(f"{BASE}/partners/{pid}/agreements", json={"reference": "FICT-DRAFT"},
                      headers=admin["headers"])
    assert res.status_code == 201
    draft = res.get_json()["data"]
    assert draft["partnerShareBps"] is None and draft["wsfShareBps"] is None
    assert any("revenue share" in p for p in draft["problems"])
    res = client.post(f"{BASE}/agreements/{draft['id']}/approve", headers=approver["headers"])
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "agreement_incomplete"


def test_share_validation_and_programs_must_belong_to_partner(client, app, admin):
    org_id, other_org = make_org(app), make_org(app)
    own, foreign = make_program(app, org_id), make_program(app, other_org)
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    for bad in (-1, 10001, 50.5, "6000", True):
        res = client.post(f"{BASE}/partners/{pid}/agreements", json=full_agreement_body([own], partnerShareBps=bad),
                          headers=admin["headers"])
        assert res.status_code == 422, bad
    res = client.post(f"{BASE}/partners/{pid}/agreements", json=full_agreement_body([foreign]),
                      headers=admin["headers"])
    assert res.status_code == 422
    res = client.post(f"{BASE}/partners/{pid}/agreements", json=full_agreement_body([own], partnerShareBps=3333),
                      headers=admin["headers"])
    data = res.get_json()["data"]
    assert (data["partnerShareBps"], data["wsfShareBps"]) == (3333, 6667)
    assert data["minimumPayout"]["KES"]["amountMinor"] == 100000


def test_circle_or_lifetime_inclusion_is_refused_without_compensation_model(client, app, admin, approver):
    org_id = make_org(app)
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    aid = client.post(f"{BASE}/partners/{pid}/agreements",
                      json=full_agreement_body([make_program(app, org_id)], circleEligible=True),
                      headers=admin["headers"]).get_json()["data"]["id"]
    res = client.post(f"{BASE}/agreements/{aid}/approve", headers=approver["headers"])
    assert res.status_code == 422
    assert any("O22" in p for p in res.get_json()["error"]["details"]["problems"])


def test_activation_requires_active_partner(client, app, admin, approver):
    org_id = make_org(app)
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    aid = client.post(f"{BASE}/partners/{pid}/agreements", json=full_agreement_body([make_program(app, org_id)]),
                      headers=admin["headers"]).get_json()["data"]["id"]
    assert client.post(f"{BASE}/agreements/{aid}/approve", headers=approver["headers"]).status_code == 200
    res = client.post(f"{BASE}/agreements/{aid}/activate", headers=approver["headers"])
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "partner_not_active"


def test_approved_terms_are_frozen_in_service_and_database(client, app, admin, approver):
    ids = active_partner(client, app, admin, approver)
    res = client.put(f"{BASE}/agreements/{ids['agreement_id']}", json={"partnerShareBps": 9000},
                     headers=admin["headers"])
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "agreement_locked"
    # Even a direct database write is refused.
    from app.extensions import db
    from app.models.partners import PartnerAgreement

    with app.app_context():
        agreement = db.session.get(PartnerAgreement, ids["agreement_id"])
        agreement.partner_share_bps = 9000
        agreement.wsf_share_bps = 1000
        with pytest.raises(DBAPIError):
            db.session.commit()
        db.session.rollback()
        agreement = db.session.get(PartnerAgreement, ids["agreement_id"])
        assert agreement.partner_share_bps == 6000
        agreement.status = "draft"
        with pytest.raises(DBAPIError):
            db.session.commit()
        db.session.rollback()


def test_new_version_supersedes_only_on_activation(client, app, admin, approver):
    ids = active_partner(client, app, admin, approver)
    res = client.post(f"{BASE}/agreements/{ids['agreement_id']}/new-version", headers=admin["headers"])
    assert res.status_code == 201
    v2 = res.get_json()["data"]
    assert v2["version"] == 2 and v2["status"] == "draft" and v2["partnerShareBps"] == 6000
    assert client.post(f"{BASE}/agreements/{ids['agreement_id']}/new-version",
                       headers=admin["headers"]).status_code == 409  # one draft at a time
    assert client.put(f"{BASE}/agreements/{v2['id']}", json={"partnerShareBps": 5000},
                      headers=admin["headers"]).status_code == 200
    v1 = client.get(f"{BASE}/agreements/{ids['agreement_id']}", headers=admin["headers"]).get_json()["data"]
    assert v1["status"] == "active" and v1["partnerShareBps"] == 6000
    for action in ("approve", "activate"):
        assert client.post(f"{BASE}/agreements/{v2['id']}/{action}", headers=approver["headers"]).status_code == 200
    v1 = client.get(f"{BASE}/agreements/{ids['agreement_id']}", headers=admin["headers"]).get_json()["data"]
    assert v1["status"] == "superseded" and v1["partnerShareBps"] == 6000


def test_expired_and_suspended_agreements_cover_nothing(client, app, admin, approver):
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.services.partners import covering_agreement

    ids = active_partner(client, app, admin, approver, effectiveTo="2027-06-30")
    import datetime as dt

    with app.app_context():
        program = db.session.get(LearningProgram, ids["program_id"])
        assert covering_agreement(program, on=dt.date(2026, 3, 1)).id == ids["agreement_id"]
        assert covering_agreement(program, on=dt.date(2027, 7, 1)) is None
    from app.models.partners import PartnerAgreement
    from app.services.partners import effective_status

    with app.app_context():
        assert effective_status(db.session.get(PartnerAgreement, ids["agreement_id"]), dt.date(2027, 7, 1)) == "expired"

    ids2 = active_partner(client, app, admin, approver)
    assert client.post(f"{BASE}/agreements/{ids2['agreement_id']}/suspend", json={},
                       headers=approver["headers"]).status_code == 422
    assert client.post(f"{BASE}/agreements/{ids2['agreement_id']}/suspend", json={"reason": "Fictional review"},
                       headers=approver["headers"]).status_code == 200
    with app.app_context():
        assert covering_agreement(db.session.get(LearningProgram, ids2["program_id"])) is None
    assert client.post(f"{BASE}/agreements/{ids2['agreement_id']}/resume",
                       headers=approver["headers"]).status_code == 200


def test_program_cannot_be_covered_by_two_active_agreements(client, app, admin, approver):
    ids = active_partner(client, app, admin, approver)
    res = client.post(f"{BASE}/partners/{ids['partner_id']}/agreements",
                      json=full_agreement_body([ids["program_id"]]), headers=admin["headers"])
    aid = res.get_json()["data"]["id"]
    assert client.post(f"{BASE}/agreements/{aid}/approve", headers=approver["headers"]).status_code == 200
    res = client.post(f"{BASE}/agreements/{aid}/activate", headers=approver["headers"])
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "program_already_covered"


def test_partner_termination_ends_agreements_but_keeps_them(client, app, admin, approver):
    ids = active_partner(client, app, admin, approver)
    res = client.post(f"{BASE}/partners/{ids['partner_id']}/status",
                      json={"status": "terminated", "reason": "Fictional end"}, headers=admin["headers"])
    assert res.status_code == 200
    agreement = res.get_json()["data"]["agreements"][0]
    assert agreement["status"] == "terminated" and agreement["partnerShareBps"] == 6000


def test_one_finance_approval_step_and_settlement_method(client, app, admin, approver):
    """Simplification: one finance manager approves and activates (no second
    approver, no finance.approve permission). Settlement is manual only until
    Paystack split settlement is confirmed for WSF's account."""
    org_id = make_org(app)
    pid = _partner(client, approver, org_id).get_json()["data"]["id"]
    body = full_agreement_body([make_program(app, org_id)], paystackSubaccountCode="ACCT_fict123")
    created = client.post(f"{BASE}/partners/{pid}/agreements", json=body, headers=approver["headers"])
    assert created.status_code == 201
    data = created.get_json()["data"]
    assert (data["settlementMethod"], data["paystackSubaccountCode"]) == ("manual", "ACCT_fict123")
    aid = data["id"]
    for bad in ({"settlementMethod": "paystack_split"}, {"settlementMethod": "transfer"},
                {"paystackSubaccountCode": "1234567890"}, {"paystackSubaccountCode": "ACCT_ bad"}):
        assert client.put(f"{BASE}/agreements/{aid}", json=bad, headers=approver["headers"]).status_code == 422, bad
    assert client.post(f"{BASE}/agreements/{aid}/approve", headers=admin["headers"]).status_code == 403
    assert client.post(f"{BASE}/agreements/{aid}/approve", headers=approver["headers"]).status_code == 200
    from app.extensions import db
    from app.models.partners import PartnerAgreement
    from app.services.partners import terms_snapshot

    with app.app_context():
        terms = terms_snapshot(db.session.get(PartnerAgreement, aid))
    assert (terms["settlementMethod"], terms["paystackSubaccountCode"]) == ("manual", "ACCT_fict123")


def test_members_are_scoped_and_validated(client, app, admin):
    pid = _partner(client, admin, make_org(app)).get_json()["data"]["id"]
    person = register(client, app)
    url = f"{BASE}/partners/{pid}/members"
    assert client.post(url, json={"email": "nobody@example.test", "role": "owner"},
                       headers=admin["headers"]).status_code == 404
    assert client.post(url, json={"email": person["email"], "role": "admin"},
                       headers=admin["headers"]).status_code == 422
    res = client.post(url, json={"email": person["email"], "role": "content_editor"}, headers=admin["headers"])
    assert res.status_code == 201
    member = res.get_json()["data"]["members"][0]
    assert client.post(url, json={"email": person["email"], "role": "owner"},
                       headers=admin["headers"]).status_code == 409
    # The membership grants no global permission.
    assert client.get(f"{BASE}/partners", headers=person["headers"]).status_code == 403
    other = _partner(client, admin, make_org(app)).get_json()["data"]["id"]
    assert client.delete(f"{BASE}/partners/{other}/members/{member['id']}",
                         headers=admin["headers"]).status_code == 404
    assert client.delete(f"{url}/{member['id']}", headers=admin["headers"]).status_code == 200


def test_activation_switches_default_off_and_are_audited(client, app, approver):
    data = client.get(f"{BASE}/activation", headers=approver["headers"]).get_json()["data"]
    assert all(flag["enabled"] is False for flag in data)
    assert client.put(f"{BASE}/activation", json={"bogus": True}, headers=approver["headers"]).status_code == 422
    assert client.put(f"{BASE}/activation", json={"bundles": "yes"}, headers=approver["headers"]).status_code == 422
    res = client.put(f"{BASE}/activation", json={"partnerBundles": True, "bundles": True}, headers=approver["headers"])
    flags = {f["key"]: f for f in res.get_json()["data"]}
    assert flags["bundles"]["enabled"] is True and flags["partnerBundles"]["blockedReason"]
    from app.models.audit import AuditLog
    from app.services.commerce_activation import is_enabled

    with app.app_context():
        assert is_enabled("bundles") is True
        assert is_enabled("partnerBundles") is False  # blocked in code until O11
        assert AuditLog.query.filter_by(action="commerce.activation_changed").count() == 1


def test_concurrent_edit_of_draft_agreement_is_refused(client, app, admin):
    org_id = make_org(app)
    pid = _partner(client, admin, org_id).get_json()["data"]["id"]
    draft = client.post(f"{BASE}/partners/{pid}/agreements", json={"reference": "FICT-C"},
                        headers=admin["headers"]).get_json()["data"]
    stale = draft["updatedAt"]
    assert client.put(f"{BASE}/agreements/{draft['id']}", json={"payoutTerms": "A", "expectedUpdatedAt": stale},
                      headers=admin["headers"]).status_code == 200
    res = client.put(f"{BASE}/agreements/{draft['id']}", json={"payoutTerms": "B", "expectedUpdatedAt": stale},
                     headers=admin["headers"])
    assert res.status_code == 409
