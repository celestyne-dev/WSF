"""Phase 6: curriculum removal is confirmed when it would delete learner
progress, and the admin enrollment list shows outcomes and filters by date."""
from datetime import date, timedelta

from tests.conftest import auth_headers
from tests.test_learning_access_phase2 import _course, _learner, _publish
from tests.test_learning_assessments_phase4 import RIGHT, _setup
from tests.test_learning_cms import editor_token, instructor_slug  # noqa: F401


def test_removing_lessons_with_progress_needs_confirmation(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.models.learning_enrollment import LearningEnrollment, LearningLessonProgress

    h = auth_headers(editor_token)
    pid, (first, second) = _course(client, h, instructor_slug)
    _publish(client, h, instructor_slug, pid)
    learner = _learner(client)
    eid = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner).get_json()["data"]["enrollment"]["id"]
    client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{second}/complete", headers=learner)
    module = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]["modules"][0]
    keep_first = {"modules": [{"id": module["id"], "title": "M1", "lessons": [
        {"id": first, "title": "Preview lesson", "lessonType": "text", "content": module["lessons"][0]["content"]}]}]}

    refused = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", json=keep_first, headers=h)
    assert refused.status_code == 409
    error = refused.get_json()["error"]
    assert error["code"] == "curriculum_removal_confirmation_required"
    assert error["details"]["lessons"] == [{"lessonId": second, "title": "Locked lesson", "learnersWithProgress": 1}]
    with app.app_context():  # nothing changed
        assert LearningLessonProgress.query.filter_by(lesson_id=second).count() == 1
    lessons = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]["modules"][0]["lessons"]
    assert [l["id"] for l in lessons] == [first, second]

    # Removing a lesson nobody has progress on needs no confirmation.
    keep_second = {"modules": [{"id": module["id"], "title": "M1", "lessons": [
        {"id": second, "title": "Locked lesson", "lessonType": "text", "content": module["lessons"][1]["content"]}]}]}
    assert client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", json=keep_second, headers=h).status_code == 200

    confirmed = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", json={**keep_first, "confirmRemoval": True}, headers=h)
    # `first` was removed above, so re-adding it by id is a 404; use a fresh lesson instead.
    assert confirmed.status_code == 404
    replace = {"confirmRemoval": True, "modules": [{"id": module["id"], "title": "M1", "lessons": [
        {"title": "New lesson", "lessonType": "text", "content": [{"type": "paragraph", "text": "x"}]}]}]}
    assert client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", json=replace, headers=h).status_code == 200
    with app.app_context():
        assert LearningEnrollment.query.filter_by(id=eid).count() == 1  # the enrollment itself is kept
        assert LearningLessonProgress.query.filter_by(lesson_id=second).count() == 0


def test_admin_enrollments_show_outcomes_and_filter_by_date(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)
    client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": {"q1": ["a"]}}, headers=learner)
    client.post(f"/api/v1/learning-enrollments/{eid}/assessment", json={"answers": RIGHT}, headers=learner)
    url = f"/api/v1/learning/admin/programs/{pid}/enrollments"
    row = client.get(url, headers=h).get_json()["data"]["items"][0]
    assert row["final_assessment_passed"] is True and row["final_assessment_best_score"] == 100
    assert row["final_assessment_attempts"] == 2 and row["certificate_number"].startswith("WSF-")
    assert "answers" not in str(row)
    today = date.today()
    assert len(client.get(url, query_string={"enrolled_from": today.isoformat()}, headers=h).get_json()["data"]["items"]) == 1
    tomorrow = (today + timedelta(days=1)).isoformat()
    assert client.get(url, query_string={"enrolled_from": tomorrow}, headers=h).get_json()["data"]["items"] == []
    assert client.get(url, query_string={"enrolled_to": "not-a-date"}, headers=h).status_code == 422
    assert client.get(url, headers=learner).status_code == 403  # learners never see the admin list
