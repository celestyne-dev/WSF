"""Batch D3b: partner overview, aggregate reports and organization page.
FICTIONAL partners, learners and amounts only."""
import json

import pytest

from tests.batch_d_helpers import make_partner_payment, recognize, register
from tests.test_partner_content_d3a import COM, P, _draft, _member, _partner  # noqa: F401


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


def _enroll(program_id, n, completed=0):
    import datetime as dt

    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.user import User

    users = []
    for i in range(n):
        u = User(email=f"fict-learner-{program_id}-{i}@example.test", first_name="Fictional", last_name=f"Learner{i}")
        u.set_password("supersecret1")
        db.session.add(u)
        users.append(u)
    db.session.flush()
    now = dt.datetime.now(dt.timezone.utc)
    for i, u in enumerate(users):
        db.session.add(LearningEnrollment(learning_program_id=program_id, user_id=u.id, status="active",
                                          completed_at=now if i < completed else None))
    db.session.commit()


def test_reports_are_aggregate_and_private(client, app, admin, fin):
    from tests.batch_d_helpers import active_partner

    ids = active_partner(client, app, admin, fin)
    owner = _member(client, app, admin, {"partner_id": ids["partner_id"]}, role="owner")
    viewer = _member(client, app, admin, {"partner_id": ids["partner_id"]}, role="reporting_viewer")
    _enroll(ids["program_id"], 6, completed=3)
    recognize(app, make_partner_payment(app, ids, amount_minor=250000))

    data = client.get(f"{P}/{ids['partner_id']}/reports", headers=owner["headers"]).get_json()["data"]
    row = next(r for r in data["programs"] if r["id"] == ids["program_id"])
    assert (row["enrolled"], row["completed"], row["completionRate"], row["smallCohort"]) == (6, 3, 50, False)
    assert row["sales"][0]["currency"] == "KES" and row["sales"][0]["sales"] == 1
    assert row["sales"][0]["chargedMinor"] == 250000 and row["sales"][0]["earningsMinor"] == 150000
    assert data["includesFinance"] and {p["currency"] for p in data["payoutTotals"]} == {"KES", "USD"}
    assert sum(m["enrolled"] for m in data["trend"]) == 6 and len(data["trend"]) == 12
    text = json.dumps(data)
    assert "@example.test" not in text and "Learner" not in text and "buyer" not in text

    # A reporting viewer gets the learning aggregates but no money.
    data = client.get(f"{P}/{ids['partner_id']}/reports", headers=viewer["headers"]).get_json()["data"]
    assert not data["includesFinance"] and "payoutTotals" not in data
    assert all("sales" not in r for r in data["programs"])


def test_small_cohort_rate_is_withheld(client, app, admin):
    a = _partner(client, app, admin)
    a["editor"] = _member(client, app, admin, a)
    owner = _member(client, app, admin, a, role="owner")
    prog = _draft(client, a)
    _enroll(prog["id"], 2, completed=1)
    row = client.get(f"{P}/{a['partner_id']}/reports", headers=owner["headers"]).get_json()["data"]["programs"][0]
    assert row["enrolled"] == 2 and row["completionRate"] is None and row["smallCohort"] is True


def test_overview_and_organization_scoping(client, app, admin, fin):
    from tests.batch_d_helpers import active_partner, full_agreement_body, make_program

    ids = active_partner(client, app, admin, fin)
    a = {"partner_id": ids["partner_id"], "org_id": ids["org_id"]}
    a["editor"] = _member(client, app, admin, a)
    owner = _member(client, app, admin, a, role="owner")
    finance = _member(client, app, admin, a, role="finance_viewer")
    b = _partner(client, app, admin)
    _draft(client, a, title="Fictional Draft One")
    # A draft agreement (WSF's working document) is never shown to the partner.
    prog_id = make_program(app, a["org_id"], price=2500)
    client.post(f"{COM}/partners/{a['partner_id']}/agreements", json=full_agreement_body([prog_id]),
                headers=admin["headers"])

    ov = client.get(f"{P}/{a['partner_id']}/overview", headers=finance["headers"]).get_json()["data"]
    assert ov["programs"]["draft"] == 1 and ov["actionItems"][0]["kind"] == "draft_not_submitted"
    assert all(set(r) == {"programId", "title", "action", "at"} for r in ov["recentActivity"])

    org = client.get(f"{P}/{a['partner_id']}/organization", headers=owner["headers"]).get_json()["data"]
    assert org["yourRole"] == "owner" and all("email" in m for m in org["team"])
    assert [ag["status"] for ag in org["agreements"]] == ["active"] and "partnerShareBps" in org["agreements"][0]
    org = client.get(f"{P}/{a['partner_id']}/organization", headers=a["editor"]["headers"]).get_json()["data"]
    assert all("email" not in m for m in org["team"]) and "partnerShareBps" not in org["agreements"][0]

    for path in ("overview", "reports", "organization"):
        assert client.get(f"{P}/{b['partner_id']}/{path}", headers=owner["headers"]).status_code == 404
    assert client.get(f"{P}/{a['partner_id']}/reports", headers=a["editor"]["headers"]).status_code == 403
