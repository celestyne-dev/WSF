"""Batch D final verification: a learner who PAID for a partner course keeps
every learner-facing endpoint while WSF withdraws the course and reopens it
for partner revisions (D3c), and a refund still ends that access.

Paystack and email are mocked; every organization, person and amount is
FICTIONAL test data."""
import datetime as dt
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import register
from tests.test_guest_checkout import sent  # noqa: F401  (fixture)
from tests.test_learning_expansion_phase4 import PDF, _access, _download, _place, _upload
from tests.test_partner_checkout_d2 import COM, FIN, _buy, _ready, _slug, _verify
from tests.test_partner_content_d3c import QUESTIONS

LE = "/api/v1/learning-enrollments"
RIGHT = {"q1": ["a"], "q2": ["a", "b"], "q3": ["true"], "q4": ["a"]}


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


@pytest.fixture
def protected_root(app, tmp_path):
    app.config["PROTECTED_MEDIA_ROOT"] = str(tmp_path)
    return tmp_path


def _enroll(client, program_id, who):
    with patch("app.api.v1.learning_enrollments._send_enrollment_confirmation_email"):
        r = client.post(LE, json={"program_id": program_id}, headers=who["headers"])
    assert r.status_code in (200, 201), r.get_json()
    return r.get_json()["data"]["enrollment"]["id"]


def _final(client, who, eid):
    r = client.post(f"{LE}/{eid}/assessments/sessions", json={"scope": "final"}, headers=who["headers"])
    assert r.status_code in (200, 201), r.get_json()
    sid = r.get_json()["data"]["sessionId"]
    return client.post(f"{LE}/{eid}/assessments/sessions/{sid}/submit", json={"answers": RIGHT},
                       headers=who["headers"])


def test_paid_partner_learner_keeps_access_through_withdrawal_and_reopening(client, app, admin, fin, sent,
                                                                          protected_root):
    from app.extensions import db
    from app.models.finance import PartnerSale
    from app.models.learning import LearningProgram
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.resource import ResourcePurchase

    ids = _ready(client, app, admin, fin)
    pid = ids["program_id"]
    slug = _slug(app, pid)
    staff = register(client, app, role="super_admin")
    # A published, partner-authored course (as D3a/D3b leave it) with a
    # protected worksheet and a final assessment.
    program = db.session.get(LearningProgram, pid)
    program.review_status = "published"
    program.published_at = dt.datetime.now(dt.timezone.utc)
    program.final_assessment = QUESTIONS
    db.session.commit()
    lesson_id = program.modules[0].lessons[0].id
    up = _upload(client, staff["headers"], pid, data=PDF)
    assert up.status_code == 201, up.get_json()
    material_id = up.get_json()["data"]["id"]
    _place(app, lesson_id, material_id)

    buyer = register(client, app)
    reference = _buy(client, buyer, slug)[0].get_json()["data"]["reference"]
    _verify(client, app, buyer, reference)
    eid = _enroll(client, pid, buyer)
    assert client.post(f"{LE}/{eid}/lessons/{lesson_id}/complete", headers=buyer["headers"]).status_code == 200
    assert _download(client, _access(client, lesson_id, material_id, buyer["headers"])).status_code == 200

    # WSF withdraws the course, then reopens it for the partner.
    program = db.session.get(LearningProgram, pid)
    program.status = "draft"
    db.session.commit()
    r = client.post(f"{COM}/reviews/{pid}/request-changes", json={"notes": "Fictional revision"},
                    headers=admin["headers"])
    assert r.status_code == 200, r.get_json()

    # The paying learner keeps every learner-facing endpoint.
    h = buyer["headers"]
    page = client.get(f"/api/v1/learning/{slug}", headers=h)
    assert page.status_code == 200 and page.get_json()["data"]["underRevision"] is True
    assert client.get(f"{LE}/{eid}/curriculum", headers=h).status_code == 200
    assert client.delete(f"{LE}/{eid}/lessons/{lesson_id}/complete", headers=h).status_code == 200
    assert client.post(f"{LE}/{eid}/lessons/{lesson_id}/complete", headers=h).status_code == 200
    assert client.post(f"{LE}/{eid}/lessons/{lesson_id}/visit", headers=h).status_code == 200
    assert client.get(f"{LE}/{eid}/assessments", headers=h).status_code == 200
    access = _access(client, lesson_id, material_id, h)
    assert access.status_code == 200, access.get_json()
    assert _download(client, access).status_code == 200
    submitted = _final(client, buyer, eid)
    assert submitted.status_code == 200, submitted.get_json()
    assert submitted.get_json()["data"]["result"]["passed"] is True
    mine = client.get(f"{LE}/me", headers=h).get_json()["data"]
    row = next(e for e in mine if e["id"] == eid)
    assert row["program_available"] is True and row["can_access_curriculum"] is True

    # Nobody else: no page, no file, no enrolment, no purchase.
    other = register(client, app)
    assert client.get(f"/api/v1/learning/{slug}", headers=other["headers"]).status_code == 404
    assert _access(client, lesson_id, material_id, other["headers"]).status_code in (403, 404)
    assert client.post(LE, json={"program_id": pid}, headers=other["headers"]).status_code == 404
    assert client.get(f"/api/v1/learning/{slug}").status_code == 404

    # A full refund during the revision still ends access (entitlement, not the enrolment, decides).
    sale_id = PartnerSale.query.filter_by(payment_reference=reference).one().id
    r = client.post(f"{FIN}/sales/{sale_id}/adjustments", json={
        "kind": "refund", "amountMinor": 250000, "externalReference": "RF-FICT-REV", "reason": "Fictional",
        "revokeAccess": True}, headers=fin["headers"])
    assert r.status_code == 200, r.get_json()
    assert ResourcePurchase.query.filter_by(user_id=buyer["id"], learning_program_id=pid).one().status == "refunded"
    assert client.get(f"/api/v1/learning/{slug}", headers=h).status_code == 404
    assert client.get(f"{LE}/{eid}/curriculum", headers=h).status_code in (403, 404)
    assert _access(client, lesson_id, material_id, h).status_code in (403, 404)

    # Progress and the passed final assessment are kept on the same records.
    enrollment = db.session.get(LearningEnrollment, eid)
    db.session.refresh(enrollment)
    assert [p.lesson_id for p in enrollment.lesson_progress] == [lesson_id]
    assert enrollment.final_assessment_passed_at is not None
