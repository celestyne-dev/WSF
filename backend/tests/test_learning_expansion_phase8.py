"""Learning expansion Phase 8: My Learning overview, course content facts and
certificate safeguards with the new completion rules."""
from sqlalchemy import event

from tests.conftest import auth_headers
from tests.test_guest_checkout import _member
from tests.test_learning_cms import editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program
from tests.test_learning_expansion_phase4 import _enroll
from tests.test_learning_expansion_phase6 import ALL_RIGHT, _q, _quiz, _start, _submit
from tests.test_learning_expansion_phase7 import _assignment, _rules


def _course(client, app, h, title):
    pid, _ = _make_program(app, lesson_count=0, registration_required=True, title=title)
    modules = [{"title": "M1", "assessment": {"title": f"{title} module check", "questions": [_q("m1")]}, "lessons": [
        {"title": "Watch", "lessonType": "text", "content": [{"type": "video", "url": "https://vimeo.com/123456789"},
                                                            {"type": "audio", "source": "external", "url": "https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"},
                                                            _quiz(title=f"{title} quiz")]},
        {"title": "Write", "lessonType": "text", "content": [_assignment(title=f"{title} plan", minWords=None),
                                                            {"type": "knowledgeCheck", "questions": [_q("k1")]}]}]}]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": modules})
    assert res.status_code == 200, res.get_json()
    return pid, res.get_json()["data"]["modules"][0]


def _count_queries(app, fn):
    from app.extensions import db

    seen = []

    def before(conn, cursor, statement, *args):
        seen.append(statement)

    engine = db.engine
    event.listen(engine, "before_cursor_execute", before)
    try:
        result = fn()
    finally:
        event.remove(engine, "before_cursor_execute", before)
    return result, len(seen)


def test_my_learning_overview_lists_what_is_pending_and_feedback(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, "Alpha")
    learner, _ = _member(client, "overview@example.invalid")
    eid = _enroll(client, pid, learner)
    data = client.get("/api/v1/learning-enrollments/me/overview", headers=learner).get_json()["data"][str(eid)]
    assert [a["title"] for a in data["pendingAssessments"]] == ["Alpha quiz", "Alpha module check"]
    assert [a["title"] for a in data["pendingAssignments"]] == ["Alpha plan"] and data["feedback"] == []
    # Pass the quiz, start (not finish) the module check, submit and get feedback on the assignment.
    lesson_watch, lesson_write = (l["id"] for l in module["lessons"])
    s = _start(client, learner, eid, scope="lesson", lessonId=lesson_watch).get_json()["data"]
    _submit(client, learner, eid, s["sessionId"], ALL_RIGHT)
    _start(client, learner, eid, scope="module", moduleId=module["id"])
    client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{lesson_write}/assignments/reflect-plan/submit", headers=learner, json={"body": "Plan"})
    sid = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"][0]["id"]
    client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "needs_revision", "feedback": "Be specific."})
    data = client.get("/api/v1/learning-enrollments/me/overview", headers=learner).get_json()["data"][str(eid)]
    assert [(a["title"], a["inProgress"]) for a in data["pendingAssessments"]] == [("Alpha module check", True)]
    assert data["pendingAssignments"][0]["statusLabel"] == "Revision requested"
    assert data["feedback"][0]["feedback"] == "Be specific."
    # Another learner never sees any of it.
    other, _ = _member(client, "overview-other@example.invalid")
    assert client.get("/api/v1/learning-enrollments/me/overview", headers=other).get_json()["data"] == {}


def test_overview_query_count_does_not_grow_with_courses(client, app, editor_token):  # noqa: F811
    from app.models.user import User
    from app.services.learning_enrollments import learning_overview

    h = auth_headers(editor_token)
    learner, uid = _member(client, "many@example.invalid")
    first, _ = _course(client, app, h, "One")
    _enroll(client, first, learner)
    user = User.query.get(uid)
    one, q1 = _count_queries(app, lambda: learning_overview(user))
    for title in ("Two", "Three", "Four"):
        pid, _ = _course(client, app, h, title)
        _enroll(client, pid, learner)
    from app.extensions import db

    db.session.expire_all()
    user = User.query.get(uid)
    four, q4 = _count_queries(app, lambda: learning_overview(user))
    assert len(one) == 1 and len(four) == 4
    assert q4 == q1, (q1, q4)


def test_course_page_states_contents_and_completion_requirements(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    pid, _ = _course(client, app, h, "Facts")
    _rules(client, h, pid, {"requireAllLessons": True, "requireLessonQuizzes": True, "requireAssignmentsPassed": True},
           sequentialUnlock="lessons")
    slug = db.session.get(LearningProgram, pid).slug
    data = client.get(f"/api/v1/learning/{slug}").get_json()["data"]
    assert data["learningComponents"] == {"videos": 1, "audio": 1, "materials": 0, "quizzes": 1, "knowledgeChecks": 1,
                                          "assignments": 1, "moduleAssessments": 1, "finalAssessment": False}
    assert data["completionSummary"] == {"requirements": ["Complete every lesson", "Pass the required lesson quizzes",
                                                          "Have the required assignments passed by a reviewer"],
                                         "sequentialUnlock": "lessons"}
    assert "m1?" not in str(data) and "Question k1?" not in str(data)  # no questions on the public page


def test_partner_and_external_courses_still_never_issue_certificates(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.models.learning_certificate import LearningCertificate
    from app.models.people import Organization
    from app.services.learning_certificates import program_issues_certificates

    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, "Partner")
    org = Organization(name="Partner Org", slug="partner-org-p8")
    db.session.add(org)
    db.session.flush()
    program = db.session.get(LearningProgram, pid)
    program.certificate_enabled = True
    program.provider_organization_id = org.id
    db.session.commit()
    assert program_issues_certificates(program) is False
    learner, _ = _member(client, "partner-learner@example.invalid")
    eid = _enroll(client, pid, learner)
    for lesson in module["lessons"]:
        client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{lesson['id']}/complete", headers=learner)
    assert LearningCertificate.query.filter_by(enrollment_id=eid).count() == 0
