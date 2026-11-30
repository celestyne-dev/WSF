"""Phase 8: first-party learning statistics — defined calculations, no
double counting, staff only, and a fixed number of queries."""
from sqlalchemy import event

from tests.conftest import auth_headers
from tests.test_learning_access_phase2 import _learner
from tests.test_learning_assessments_phase4 import RIGHT, _setup
from tests.test_learning_cms import editor_token, instructor_slug  # noqa: F401


def test_report_figures(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _payload, learner, eid = _setup(client, h, instructor_slug)  # 1 enrollment, 1 lesson completed
    url = f"/api/v1/learning-enrollments/{eid}/assessment"
    client.post(url, json={"answers": {"q1": ["a"]}}, headers=learner)  # fail
    client.post(url, json={"answers": RIGHT}, headers=learner)  # pass -> completes + certificate
    # A second learner enrolls, withdraws and re-enrolls: still ONE enrollment.
    other = _learner(client, "second-p8@example.com")
    e2 = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=other).get_json()["data"]["enrollment"]["id"]
    client.post(f"/api/v1/learning-enrollments/{e2}/withdraw", headers=other)
    client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=other)

    data = client.get("/api/v1/learning/admin/reports", query_string={"days": 30}, headers=h).get_json()["data"]
    assert data["totals"] == {"enrollments": 2, "coursesStarted": 1, "completions": 1, "completionRate": 50.0,
                              "withdrawn": 0, "certificatesIssued": 1, "certificatesRevoked": 0}
    period = data["period"]
    assert period["newEnrollments"] == 2 and period["completions"] == 1 and period["certificatesIssued"] == 1
    assert period["assessmentAttempts"] == 2 and period["assessmentPassRate"] == 50.0
    assert period["activeLearners"] == 1  # only the first learner did anything after enrolling
    assert data["enrollmentsByAccess"]["free_public"] == 2
    assert data["popularCourses"][0]["enrollments"] == 2 and data["popularCourses"][0]["completionRate"] == 50.0
    assert sum(w["enrollments"] for w in data["weeklyNewEnrollments"]) == 2
    assert "email" not in str(data) and "second-p8" not in str(data)  # aggregates only


def test_report_is_staff_only_and_validates_input(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    assert client.get("/api/v1/learning/admin/reports").status_code == 401
    assert client.get("/api/v1/learning/admin/reports", headers=_learner(client, "nosy-p8@example.com")).status_code == 403
    assert client.get("/api/v1/learning/admin/reports", query_string={"days": "abc"}, headers=h).status_code == 422
    assert client.get("/api/v1/learning/admin/reports", query_string={"days": 9999}, headers=h).get_json()["data"]["periodDays"] == 366


def test_report_query_count_does_not_grow_with_data(app):
    from app.extensions import db
    from app.services.learning_reports import learning_report

    def count_queries():
        n = {"q": 0}

        def listener(*_a, **_k):
            n["q"] += 1

        event.listen(db.engine, "before_cursor_execute", listener)
        try:
            learning_report(30)
        finally:
            event.remove(db.engine, "before_cursor_execute", listener)
        return n["q"]

    with app.app_context():
        empty = count_queries()
        assert empty <= 15
