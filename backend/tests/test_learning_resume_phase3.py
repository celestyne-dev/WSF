"""Phase 3: resume position. Opening a lesson records where the learner left
off; it never completes anything, and only the owner can record it."""
from tests.conftest import auth_headers
from tests.test_learning_access_phase2 import _course, _learner, _publish
from tests.test_learning_cms import editor_token, instructor_slug  # noqa: F401


def _enroll(client, h, pid):
    res = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=h)
    assert res.status_code in (200, 201), res.get_json()
    return res.get_json()["data"]["enrollment"]


def test_visit_records_position_without_completing(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (first, second) = _course(client, h, instructor_slug)
    _publish(client, h, instructor_slug, pid)
    learner = _learner(client)
    enrollment = _enroll(client, learner, pid)
    assert enrollment["last_lesson_id"] is None and enrollment["last_accessed_at"] is None

    res = client.post(f"/api/v1/learning-enrollments/{enrollment['id']}/lessons/{second}/visit", headers=learner)
    assert res.status_code == 200
    state = client.get("/api/v1/learning-enrollments/check", query_string={"program_id": pid}, headers=learner).get_json()["data"]["enrollment"]
    assert state["last_lesson_id"] == second and state["last_lesson_title"] == "Locked lesson"
    assert state["last_accessed_at"] is not None
    assert state["completed_lessons"] == 0 and state["completed_lesson_ids"] == []  # opening != completing
    assert state["next_lesson_id"] == first


def test_visit_is_owner_only_and_program_scoped(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (first, _second) = _course(client, h, instructor_slug)
    other_pid, (other_lesson, _x) = _course(client, h, instructor_slug)
    _publish(client, h, instructor_slug, pid)
    _publish(client, h, instructor_slug, other_pid)
    learner = _learner(client)
    enrollment = _enroll(client, learner, pid)
    url = f"/api/v1/learning-enrollments/{enrollment['id']}/lessons"
    assert client.post(f"{url}/{first}/visit").status_code == 401
    intruder = _learner(client, "intruder-p3@example.com")
    assert client.post(f"{url}/{first}/visit", headers=intruder).status_code == 404
    assert client.post(f"{url}/{other_lesson}/visit", headers=learner).status_code == 403  # another course's lesson
    client.post(f"/api/v1/learning-enrollments/{enrollment['id']}/withdraw", headers=learner)
    assert client.post(f"{url}/{first}/visit", headers=learner).status_code == 409


def test_removed_lesson_clears_resume_point_but_keeps_enrollment(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment

    h = auth_headers(editor_token)
    pid, (first, second) = _course(client, h, instructor_slug)
    _publish(client, h, instructor_slug, pid)
    learner = _learner(client)
    enrollment = _enroll(client, learner, pid)
    client.post(f"/api/v1/learning-enrollments/{enrollment['id']}/lessons/{second}/visit", headers=learner)
    module = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]["modules"][0]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"id": module["id"], "title": "M1", "lessons": [
        {"id": first, "title": "Preview lesson", "lessonType": "text", "content": module["lessons"][0]["content"]}]}]})
    assert res.status_code == 200, res.get_json()
    with app.app_context():
        row = db.session.get(LearningEnrollment, enrollment["id"])
        assert row is not None and row.status == "active" and row.last_lesson_id is None
