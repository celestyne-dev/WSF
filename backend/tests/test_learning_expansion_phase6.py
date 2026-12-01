"""Learning expansion Phase 6: lesson quizzes, module assessments and attempt
rules on the shared assessment engine (final assessment included)."""
import threading
from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers
from tests.test_guest_checkout import _member
from tests.test_learning_cms import editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program
from tests.test_learning_expansion_phase4 import _enroll


def _q(qid, correct="b", points=None, kind="single", scenario=None):
    q = {"id": qid, "prompt": f"Question {qid}?", "kind": kind, "explanation": f"Because {correct}.",
         "options": [{"id": "a", "text": "A", "correct": correct == "a"}, {"id": "b", "text": "B", "correct": correct == "b"},
                     {"id": "c", "text": "C", "correct": correct == "c"}]}
    if points:
        q["points"] = points
    if scenario:
        q["scenario"] = scenario
    return q


def _quiz(**settings):
    return {"type": "quiz", "id": "quiz-one", "title": "Lesson 1 quiz", "instructions": "<p>Answer all.</p>",
            "questions": [_q("q1"), _q("q2", correct="c", points=3, scenario="A manager asks you to cover a meeting."),
                          {"id": "q3", "prompt": "Pick A and C", "kind": "multiple",
                           "options": [{"id": "a", "text": "A", "correct": True}, {"id": "b", "text": "B"}, {"id": "c", "text": "C", "correct": True}]}],
            **settings}


def _put(client, h, pid, modules):
    return client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": modules})


def _setup(client, app, editor_token, quiz=None, module_assessment=None):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _ = _make_program(app, lesson_count=0, registration_required=True)
    module = {"title": "Module 1", "lessons": [
        {"title": "Lesson 1", "lessonType": "text", "content": [{"type": "paragraph", "text": "Read"}, quiz or _quiz()]},
        {"title": "Lesson 2", "lessonType": "text", "content": [{"type": "paragraph", "text": "More"}]}]}
    if module_assessment is not None:
        module["assessment"] = module_assessment
    res = _put(client, h, pid, [module])
    assert res.status_code == 200, res.get_json()
    data = res.get_json()["data"]["modules"][0]
    learner, uid = _member(client, f"quiz-{pid}@example.invalid")
    eid = _enroll(client, pid, learner)
    return h, pid, data, learner, eid


def _start(client, learner, eid, **ident):
    return client.post(f"/api/v1/learning-enrollments/{eid}/assessments/sessions", headers=learner, json=ident)


def _submit(client, learner, eid, sid, answers):
    return client.post(f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{sid}/submit", headers=learner, json={"answers": answers})


ALL_RIGHT = {"q1": ["b"], "q2": ["c"], "q3": ["a", "c"]}


def test_studio_quiz_validation_and_answers_never_public(client, app, editor_token):  # noqa: F811
    h, pid, module, learner, eid = _setup(client, app, editor_token)
    lesson = module["lessons"][0]
    admin_quiz = next(b for b in lesson["content"] if b["type"] == "quiz")
    assert admin_quiz["passingScore"] == 70 and admin_quiz["maxAttempts"] is None and admin_quiz["scorePolicy"] == "best"
    assert admin_quiz["questions"][1]["points"] == 3 and admin_quiz["questions"][1]["scenario"].startswith("A manager")
    # Learner curriculum and public payloads: rules only, no questions, no answers.
    cur = client.get(f"/api/v1/learning-enrollments/{eid}/curriculum", headers=learner).get_json()["data"]
    body = str(cur)
    assert "'questionCount': 3" in body and "Question q1?" not in body and "'correct'" not in body and "explanation" not in body
    # Invalid quizzes are refused with a clear message.
    bad = [
        _quiz(questions=[]),
        _quiz(questions=[{"id": "x", "prompt": "", "options": [{"text": "A", "correct": True}, {"text": "B"}]}]),
        _quiz(questions=[{"id": "x", "prompt": "P", "options": [{"text": "A"}, {"text": "B"}]}]),
    ]
    for quiz in bad:
        res = _put(client, h, pid, [{"title": "M", "lessons": [{"title": "L", "lessonType": "text", "content": [quiz]}]}])
        assert res.status_code == 422, quiz
    two = _put(client, h, pid, [{"title": "M", "lessons": [{"title": "L", "lessonType": "text", "content": [_quiz(), {**_quiz(), "id": "quiz-two"}]}]}])
    assert two.status_code == 422 and "one quiz per lesson" in two.get_json()["error"]["message"]


def test_weighted_scoring_feedback_resume_and_duplicate_submit(client, app, editor_token):  # noqa: F811
    h, pid, module, learner, eid = _setup(client, app, editor_token, quiz=_quiz(feedback="full"))
    lesson_id = module["lessons"][0]["id"]
    start = _start(client, learner, eid, scope="lesson", lessonId=lesson_id, key="quiz-one")
    assert start.status_code == 201, start.get_json()
    session = start.get_json()["data"]
    assert [q["id"] for q in session["questions"]] == ["q1", "q2", "q3"]
    assert "correct" not in str(session["questions"]) and "explanation" not in str(session["questions"])
    assert session["questions"][1]["scenario"].startswith("A manager") and session["questions"][1]["points"] == 3
    sid = session["sessionId"]
    # Autosave, then "come back later": the same attempt resumes with the saved answers.
    assert client.put(f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{sid}", headers=learner,
                      json={"answers": {"q1": ["b"], "q2": "a", "zz": ["x"], "q3": ["a", "nope"]}}).status_code == 200
    again = _start(client, learner, eid, scope="lesson", lessonId=lesson_id).get_json()["data"]
    assert again["sessionId"] == sid and again["answers"] == {"q1": ["b"], "q2": ["a"], "q3": ["a"]}
    # Weighted: q1 (1) right, q2 (3) wrong, q3 (1) right -> 2/5 = 40%.
    res = _submit(client, learner, eid, sid, {"q1": ["b"], "q2": ["a"], "q3": ["a", "c"]})
    result = res.get_json()["data"]["result"]
    assert result["score"] == 40 and result["passed"] is False
    assert result["results"][1] == {"questionId": "q2", "correct": False, "correctOptionIds": ["c"], "explanation": "Because c."}
    # A replay of the same submission records nothing new.
    assert _submit(client, learner, eid, sid, ALL_RIGHT).status_code == 409
    second = _start(client, learner, eid, scope="lesson", lessonId=lesson_id).get_json()["data"]
    assert second["sessionId"] != sid
    assert _submit(client, learner, eid, second["sessionId"], ALL_RIGHT).get_json()["data"]["result"]["score"] == 100
    states = client.get(f"/api/v1/learning-enrollments/{eid}/assessments", headers=learner).get_json()["data"]
    quiz = next(s for s in states if s["scope"] == "lesson")
    assert quiz["attemptsUsed"] == 2 and quiz["recordedScore"] == 100 and quiz["passed"] is True
    history = client.get(f"/api/v1/learning-enrollments/{eid}/assessments/history", headers=learner,
                         query_string={"scope": "lesson", "lessonId": lesson_id}).get_json()["data"]
    assert [a["score"] for a in history] == [40, 100]
    # The browser client sends snake_case query parameters (regression found in the browser run).
    snake = client.get(f"/api/v1/learning-enrollments/{eid}/assessments/history", headers=learner,
                       query_string={"scope": "lesson", "lesson_id": lesson_id, "key": "quiz-one"}).get_json()["data"]
    assert [a["score"] for a in snake] == [40, 100]


def test_attempt_limits_latest_policy_and_retake_rules(client, app, editor_token):  # noqa: F811
    h, pid, module, learner, eid = _setup(client, app, editor_token, quiz=_quiz(maxAttempts=2, scorePolicy="latest"))
    lesson_id = module["lessons"][0]["id"]
    ident = {"scope": "lesson", "lessonId": lesson_id}
    first = _start(client, learner, eid, **ident).get_json()["data"]
    _submit(client, learner, eid, first["sessionId"], ALL_RIGHT)
    second = _start(client, learner, eid, **ident).get_json()["data"]
    _submit(client, learner, eid, second["sessionId"], {})
    state = next(s for s in client.get(f"/api/v1/learning-enrollments/{eid}/assessments", headers=learner).get_json()["data"])
    assert state["recordedScore"] == 0 and state["passed"] is False and state["attemptsRemaining"] == 0  # latest counts
    blocked = _start(client, learner, eid, **ident)
    assert blocked.status_code == 409 and blocked.get_json()["error"]["code"] == "no_attempts_left"
    # No retake after a pass when the editor says so.
    h2, pid2, module2, learner2, eid2 = _setup(client, app, editor_token, quiz=_quiz(allowRetakeAfterPass=False, feedback="score"))
    ident2 = {"scope": "lesson", "lessonId": module2["lessons"][0]["id"]}
    s = _start(client, learner2, eid2, **ident2).get_json()["data"]
    out = _submit(client, learner2, eid2, s["sessionId"], ALL_RIGHT).get_json()["data"]["result"]
    assert out["passed"] is True and out["results"] == []  # "score" feedback shows no per-question detail
    assert _start(client, learner2, eid2, **ident2).get_json()["error"]["code"] == "already_passed"


def test_server_enforced_time_limit_grades_answers_saved_in_time(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning_assessment import LearningAssessmentSession

    h, pid, module, learner, eid = _setup(client, app, editor_token, quiz=_quiz(timeLimitMinutes=5))
    lesson_id = module["lessons"][0]["id"]
    s = _start(client, learner, eid, scope="lesson", lessonId=lesson_id).get_json()["data"]
    assert s["expiresAt"] and s["timeLimitMinutes"] == 5
    url = f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{s['sessionId']}"
    client.put(url, headers=learner, json={"answers": {"q1": ["b"]}})
    row = db.session.get(LearningAssessmentSession, s["sessionId"])
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.session.commit()
    late_save = client.put(url, headers=learner, json={"answers": ALL_RIGHT})
    assert late_save.status_code == 409 and late_save.get_json()["error"]["code"] == "time_expired"
    result = _submit(client, learner, eid, s["sessionId"], ALL_RIGHT).get_json()["data"]["result"]
    assert result["late"] is True and result["score"] == 20  # only q1 (1 of 5 points) was saved in time
    # The legacy one-shot endpoint cannot bypass a time limit on the final assessment.
    from app.models.learning import LearningProgram

    db.session.expire_all()
    program = db.session.get(LearningProgram, pid)
    program.final_assessment = [_q("f1")]
    program.final_assessment_settings = {"timeLimitMinutes": 10}
    db.session.commit()
    legacy = client.post(f"/api/v1/learning-enrollments/{eid}/assessment", headers=learner, json={"answers": {"f1": ["b"]}})
    assert legacy.status_code == 409 and legacy.get_json()["error"]["code"] == "session_required"


def test_editing_questions_keeps_history_meaningful(client, app, editor_token):  # noqa: F811
    from app.models.learning_assessment import LearningAssessmentVersion

    h, pid, module, learner, eid = _setup(client, app, editor_token)
    lesson = module["lessons"][0]
    ident = {"scope": "lesson", "lessonId": lesson["id"]}
    s = _start(client, learner, eid, **ident).get_json()["data"]
    _submit(client, learner, eid, s["sessionId"], ALL_RIGHT)
    open_attempt = _start(client, learner, eid, **ident).get_json()["data"]
    # The editor changes the correct answer of q1 while an attempt is open.
    changed = _quiz(questions=[_q("q1", correct="a"), _q("q2", correct="c", points=3), _quiz()["questions"][2]])
    content = [b if b["type"] != "quiz" else changed for b in lesson["content"]]
    res = _put(client, h, pid, [{"id": module["id"], "title": "Module 1", "lessons": [
        {"id": lesson["id"], "title": "Lesson 1", "lessonType": "text", "content": content},
        {"id": module["lessons"][1]["id"], "title": "Lesson 2", "lessonType": "text"}]}])
    assert res.status_code == 200
    stale = _submit(client, learner, eid, open_attempt["sessionId"], ALL_RIGHT)
    assert stale.status_code == 409 and stale.get_json()["error"]["code"] == "assessment_changed"
    history = client.get(f"/api/v1/learning-enrollments/{eid}/assessments/history", headers=learner,
                         query_string={"scope": "lesson", "lessonId": lesson["id"]}).get_json()["data"]
    assert len(history) == 1 and history[0]["score"] == 100 and history[0]["earlierVersion"] is True  # never re-scored
    fresh = _start(client, learner, eid, **ident).get_json()["data"]  # an attempt on the new version
    assert fresh["sessionId"] != open_attempt["sessionId"] and fresh["versionChanged"] is False
    assert LearningAssessmentVersion.query.count() == 2  # both question sets kept
    attempts = client.get(f"/api/v1/learning/admin/programs/{pid}/assessment-attempts", headers=h).get_json()["data"]
    assert attempts[0]["earlierVersion"] is True and attempts[0]["email"].startswith("quiz-")


def test_module_assessment_and_access_rules(client, app, editor_token):  # noqa: F811
    module_assessment = {"title": "Module 1 check", "required": True, "passingScore": 80, "shuffleQuestions": True,
                         "shuffleOptions": True, "questions": [_q(f"m{i}") for i in range(1, 7)]}
    h, pid, module, learner, eid = _setup(client, app, editor_token, module_assessment=module_assessment)
    assert module["assessment"]["questions"][0]["options"][1]["correct"] is True  # Studio sees answers
    public_slug = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]["slug"]
    public = client.get(f"/api/v1/learning/{public_slug}").get_json()["data"]
    assert "m1?" not in str(public) and "'correct'" not in str(public)
    s = _start(client, learner, eid, scope="module", moduleId=module["id"]).get_json()["data"]
    assert sorted(q["id"] for q in s["questions"]) == [f"m{i}" for i in range(1, 7)]
    for q in s["questions"]:
        assert sorted(o["id"] for o in q["options"]) == ["a", "b", "c"]
    result = _submit(client, learner, eid, s["sessionId"], {f"m{i}": ["b"] for i in range(1, 6)}).get_json()["data"]["result"]
    assert result["score"] == 83 and result["passed"] is True  # 5 of 6, pass mark 80
    # Someone else's enrollment, anonymous, and a withdrawn learner are refused.
    other, _ = _member(client, "intruder@example.invalid")
    assert _start(client, other, eid, scope="module", moduleId=module["id"]).status_code == 404
    assert client.post(f"/api/v1/learning-enrollments/{eid}/assessments/sessions", json={"scope": "module"}).status_code == 401
    client.post(f"/api/v1/learning-enrollments/{eid}/withdraw", headers=learner)
    assert _start(client, learner, eid, scope="module", moduleId=module["id"]).status_code == 409
    assert _start(client, learner, eid, scope="nope").status_code in (409, 422)


def test_final_assessment_keeps_history_and_gains_limits(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.models.learning_enrollment import LearningAssessmentAttempt

    h, pid, module, learner, eid = _setup(client, app, editor_token)
    program = db.session.get(LearningProgram, pid)
    program.final_assessment = [_q("f1"), _q("f2")]
    program.final_assessment_required = True
    db.session.commit()
    # An attempt recorded before Phase 6 (no scope details, no version).
    db.session.add(LearningAssessmentAttempt(enrollment_id=eid, learning_program_id=pid, score=50, passed=False,
                                             passing_score=70, question_count=2))
    db.session.commit()
    from tests.test_learning_cms import _base_payload

    payload = _base_payload(program.primary_instructor.slug, status="published", registrationRequired=True,
                            finalAssessmentSettings={"maxAttempts": 2, "feedback": "correctness", "title": "Course exam"})
    payload.pop("slug", None)
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json=payload)
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["final_assessment_settings"]["maxAttempts"] == 2
    legacy = client.post(f"/api/v1/learning-enrollments/{eid}/assessment", headers=learner, json={"answers": {"f1": ["b"], "f2": ["a"]}})
    assert legacy.status_code == 200, legacy.get_json()
    assert legacy.get_json()["data"]["result"]["results"] == [{"questionId": "f1", "correct": True}, {"questionId": "f2", "correct": False}]
    # The legacy attempt counts, so this was attempt 2 of 2.
    again = client.post(f"/api/v1/learning-enrollments/{eid}/assessment", headers=learner, json={"answers": {"f1": ["b"], "f2": ["b"]}})
    assert again.status_code == 409 and again.get_json()["error"]["code"] == "no_attempts_left"
    assert LearningAssessmentAttempt.query.filter_by(enrollment_id=eid, scope="final").count() == 2
    states = client.get(f"/api/v1/learning-enrollments/{eid}/assessments", headers=learner).get_json()["data"]
    final = next(s for s in states if s["scope"] == "final")
    assert final["title"] == "Course exam" and final["attemptsUsed"] == 2 and final["recordedScore"] == 50
    export = client.get("/api/v1/account/export", headers=learner).get_json()
    assert "assessment_attempts" in str(export) and "'answers'" not in str(export.get("learning_enrollments"))


def test_concurrent_submissions_record_one_attempt(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningAssessmentAttempt, LearningEnrollment
    from app.services.learning_quizzes import find_assessment, submit_session
    from app.models.learning_assessment import LearningAssessmentSession

    h, pid, module, learner, eid = _setup(client, app, editor_token)
    s = _start(client, learner, eid, scope="lesson", lessonId=module["lessons"][0]["id"]).get_json()["data"]
    outcomes = []
    barrier = threading.Barrier(4)

    def worker():
        with app.app_context():
            enrollment = db.session.get(LearningEnrollment, eid)
            session = db.session.get(LearningAssessmentSession, s["sessionId"])
            assessment = find_assessment(enrollment.learning_program, "lesson", lesson_id=module["lessons"][0]["id"])
            barrier.wait()
            try:
                submit_session(enrollment, session, assessment, ALL_RIGHT)
                db.session.commit()
                outcomes.append("ok")
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                outcomes.append(getattr(exc, "code", type(exc).__name__))
            finally:
                db.session.remove()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert outcomes.count("ok") == 1, outcomes
    db.session.expire_all()
    assert LearningAssessmentAttempt.query.filter_by(enrollment_id=eid, scope="lesson").count() == 1
