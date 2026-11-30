"""Phase 9: transactional learning emails — escaped, linked to the course,
sent once, and never able to undo the learning change they report."""
from unittest.mock import patch

from tests.conftest import auth_headers
from tests.test_learning_assessments_phase4 import QUESTIONS, RIGHT, _setup
from tests.test_learning_certificates_phase5 import _unverify
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401

TARGET = "app.services.learning_emails.send_email"


def _capture(result=True):
    sent = []

    def fake(to, subject, text_body, html_body=None, **kwargs):
        sent.append({"to": to, "subject": subject, "text": text_body, "html": html_body, "category": kwargs.get("category")})
        return result

    return sent, patch(TARGET, side_effect=fake)


def test_enrollment_email_is_escaped_and_links_to_the_course(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    payload = _base_payload(instructor_slug, title="Lead <b>boldly</b> & well", registrationRequired=False)
    pid = client.post("/api/v1/learning/admin/programs", json=payload, headers=h).get_json()["data"]["id"]
    slug = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=dict(payload, status="published"), headers=h).get_json()["data"]["slug"]
    from tests.test_learning_access_phase2 import _learner

    learner = _learner(client, "mail-p9@example.com")
    sent, patcher = _capture()
    with patcher:
        client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner)
        client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner)  # idempotent: no 2nd email
    assert len(sent) == 1 and sent[0]["category"] == "transactional"
    assert "<b>boldly</b>" not in sent[0]["html"] and "Lead &lt;b&gt;boldly&lt;/b&gt; &amp; well" in sent[0]["html"]
    assert f"/learning/{slug}" in sent[0]["text"] and "/account/learning" in sent[0]["text"]


def test_completion_email_sent_once_with_certificate_and_no_answers(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    sent, patcher = _capture()
    with patcher:
        pid, _payload, learner, eid = _setup(client, h, instructor_slug)
        client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
        client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
    completion = [m for m in sent if m["subject"].startswith("Course complete")]
    assert len(completion) == 1
    body = completion[0]["text"] + completion[0]["html"]
    assert "WSF-" in body and "/certificates/verify/" in body
    for q in QUESTIONS:  # never the questions or answers
        assert q["prompt"] not in body


def test_delivery_failure_never_undoes_completion(client, app, editor_token, instructor_slug, caplog):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment

    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)
    _sent, patcher = _capture(result=False)
    with patcher:
        res = client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
    assert res.status_code == 200 and res.get_json()["data"]["result"]["completed"] is True
    db.session.expire_all()
    with app.app_context():
        assert db.session.get(LearningEnrollment, eid).completed_at is not None
    assert "Learning email delivery failed" in caplog.text


def test_certificate_ready_email_after_verification(client, app, editor_token, instructor_slug):  # noqa: F811
    from datetime import datetime, timedelta, timezone

    from app.extensions import db
    from app.models.email_verification import EmailVerificationToken
    from app.services.email_verification import _hash, verify_token

    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)
    user_id = _unverify(app, "assess-p4@example.com")
    sent, patcher = _capture()
    with patcher:
        client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
        with app.app_context():
            db.session.add(EmailVerificationToken(user_id=user_id, email="assess-p4@example.com", token_hash=_hash("tok-p9"),
                                                  expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.session.commit()
            assert verify_token("tok-p9", "supersecret1")[0] == "verified"
    subjects = [m["subject"] for m in sent]
    assert sum(s.startswith("Course complete") for s in subjects) == 1
    assert sum(s.startswith("Your certificate is ready") for s in subjects) == 1
    pending = next(m for m in sent if m["subject"].startswith("Course complete"))
    assert "Confirm your email address" in pending["text"]
