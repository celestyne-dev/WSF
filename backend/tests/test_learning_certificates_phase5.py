"""Phase 5: new certificates need a verified email. A learner whose email
isn't verified (a legacy account) still completes the course; the
certificate is issued as soon as the email is verified, and existing
certificates are never touched."""
from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers
from tests.test_learning_assessments_phase4 import RIGHT, _setup
from tests.test_learning_cms import editor_token, instructor_slug  # noqa: F401


def _unverify(app, email):
    from app.extensions import db
    from app.models.user import User

    with app.app_context():
        user = User.query.filter_by(email=email).first()
        user.email_verified_at = None
        user.email_verification_required = False  # a legacy account: full access, verification offered
        db.session.commit()
        user_id = user.id
    db.session.expire_all()  # requests reuse the fixture's session: drop its cached copy
    return user_id


def test_certificate_waits_for_email_verification(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.extensions import db
    from app.models.email_verification import EmailVerificationToken
    from app.models.learning_certificate import LearningCertificate
    from app.services.email_verification import _hash, verify_token

    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)
    user_id = _unverify(app, "assess-p4@example.com")
    result = client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner).get_json()["data"]
    assert result["result"]["completed"] is True  # completion is recorded regardless
    assert result["enrollment"]["certificate"] is None
    assert result["enrollment"]["certificate_pending_verification"] is True
    with app.app_context():
        assert LearningCertificate.query.filter_by(learning_program_id=pid).count() == 0
        db.session.add(EmailVerificationToken(user_id=user_id, email="assess-p4@example.com", token_hash=_hash("raw-token-p5"),
                                              expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.session.commit()
        outcome, _user = verify_token("raw-token-p5", "supersecret1")
        assert outcome == "verified"
        certs = LearningCertificate.query.filter_by(learning_program_id=pid, status="active").all()
        assert len(certs) == 1 and certs[0].enrollment_id == eid
        # Idempotent: no duplicate on a second pass.
        from app.models.user import User
        from app.services.learning_certificates import issue_pending_certificates

        assert issue_pending_certificates(db.session.get(User, user_id)) == []


def test_existing_certificates_survive_unverified_state(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.models.learning_certificate import LearningCertificate

    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)
    client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
    _unverify(app, "assess-p4@example.com")
    with app.app_context():
        assert LearningCertificate.query.filter_by(learning_program_id=pid, status="active").count() == 1
    mine = client.get("/api/v1/certificates/me", headers=learner)
    assert mine.status_code == 200 and len(mine.get_json()["data"]) == 1
