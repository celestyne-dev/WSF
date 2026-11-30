"""Phase 4: final-assessment attempts are kept (scores only), the pass mark
is enforced server-side, answers never leak, and a failed attempt never
completes the course or issues a certificate."""
from tests.conftest import auth_headers
from tests.test_learning_access_phase2 import _learner
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401

QUESTIONS = [
    {"id": "q1", "prompt": "Two plus two?", "kind": "single", "explanation": "Arithmetic.",
     "options": [{"id": "a", "text": "3"}, {"id": "b", "text": "4", "correct": True}]},
    {"id": "q2", "prompt": "Sky is blue?", "kind": "true_false",
     "options": [{"id": "true", "text": "True", "correct": True}, {"id": "false", "text": "False"}]},
]
RIGHT, WRONG = {"q1": ["b"], "q2": ["true"]}, {"q1": ["a"], "q2": ["false"]}


def _setup(client, h, instructor):
    payload = _base_payload(instructor, finalAssessment=QUESTIONS, finalAssessmentRequired=True,
                            finalAssessmentPassingScore=100, certificateEnabled=True, registrationRequired=False)
    pid = client.post("/api/v1/learning/admin/programs", json=payload, headers=h).get_json()["data"]["id"]
    lesson = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "Only lesson", "lessonType": "text", "content": [{"type": "paragraph", "text": "Body"}]}]}]}).get_json()["data"]["modules"][0]["lessons"][0]["id"]
    client.patch(f"/api/v1/learning/admin/programs/{pid}", json=dict(payload, status="published"), headers=h)
    learner = _learner(client, "assess-p4@example.com")
    enrollment = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner).get_json()["data"]["enrollment"]
    client.post(f"/api/v1/learning-enrollments/{enrollment['id']}/lessons/{lesson}/complete", headers=learner)
    return pid, payload, learner, enrollment["id"]


def test_attempts_recorded_without_answers_and_pass_mark_enforced(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.models.learning_certificate import LearningCertificate
    from app.models.learning_enrollment import LearningAssessmentAttempt

    h = auth_headers(editor_token)
    pid, payload, learner, eid = _setup(client, h, instructor_slug)
    url = f"/api/v1/learning-enrollments/{eid}/assessment"
    questions = client.get(url, headers=learner).get_json()["data"]
    assert "correct" not in str(questions["questions"]) and "explanation" not in str(questions["questions"])
    assert questions["attempts"] == 0

    failed = client.post(url, json={"answers": WRONG}, headers=learner).get_json()["data"]["result"]
    assert failed["passed"] is False and failed["completed"] is False
    assert "correctOptionIds" not in str(failed)  # only right/wrong per question
    with app.app_context():
        assert LearningCertificate.query.filter_by(learning_program_id=pid).count() == 0
    half = client.post(url, json={"answers": {"q1": ["b"], "q2": ["false"]}}, headers=learner).get_json()["data"]["result"]
    assert half["score"] == 50 and half["passed"] is False  # pass mark 100 enforced
    passed = client.post(url, json={"answers": RIGHT}, headers=learner).get_json()["data"]["result"]
    assert passed["passed"] is True and passed["completed"] is True
    with app.app_context():
        attempts = LearningAssessmentAttempt.query.filter_by(enrollment_id=eid).order_by(LearningAssessmentAttempt.id).all()
        assert [(a.score, a.passed, a.passing_score, a.question_count) for a in attempts] == [(0, False, 100, 2), (50, False, 100, 2), (100, True, 100, 2)]
        assert not hasattr(attempts[0], "answers")
        assert LearningCertificate.query.filter_by(learning_program_id=pid, status="active").count() == 1
    again = client.get(url, headers=learner).get_json()["data"]
    assert again["attempts"] == 3 and again["bestScore"] == 100 and again["passed"] is True


def test_editing_questions_keeps_attempts_and_results(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningAssessmentAttempt, LearningEnrollment

    h = auth_headers(editor_token)
    pid, payload, learner, eid = _setup(client, h, instructor_slug)
    client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
    edited = dict(payload, status="published", finalAssessment=[dict(QUESTIONS[0], prompt="Edited")])
    assert client.patch(f"/api/v1/learning/admin/programs/{pid}", json=edited, headers=h).status_code == 200
    removed = dict(payload, status="published", finalAssessment=[])
    assert client.patch(f"/api/v1/learning/admin/programs/{pid}", json=removed, headers=h).status_code == 200
    with app.app_context():
        assert LearningAssessmentAttempt.query.filter_by(enrollment_id=eid).count() == 1
        enrollment = db.session.get(LearningEnrollment, eid)
        assert enrollment.final_assessment_best_score == 100 and enrollment.final_assessment_passed_at is not None
        assert enrollment.completed_at is not None


def test_final_assessment_requires_own_enrollment(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    _pid, _payload, _learner_h, eid = _setup(client, h, instructor_slug)
    url = f"/api/v1/learning-enrollments/{eid}/assessment"
    assert client.get(url).status_code == 401
    assert client.post(url, json={"answers": RIGHT}).status_code == 401
    other = _learner(client, "other-p4@example.com")
    assert client.post(url, json={"answers": RIGHT}, headers=other).status_code == 404
