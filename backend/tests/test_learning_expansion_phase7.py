"""Learning expansion Phase 7: written assignments with manual grading,
configurable completion requirements and optional sequential unlocking."""
from tests.conftest import auth_headers
from tests.test_guest_checkout import _member
from tests.test_learning_cms import _base_payload, editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program
from tests.test_learning_expansion_phase4 import _enroll
from tests.test_learning_expansion_phase6 import ALL_RIGHT, _quiz, _start, _submit


def _assignment(**kw):
    return {"type": "assignment", "id": "reflect-plan", "title": "Your 30-day plan", "kind": "project",
            "instructions": "<p>Describe your plan.</p>", "minWords": 5, "required": True, **kw}


def _course(client, app, h, lessons_content, **program_kw):
    pid, _ = _make_program(app, lesson_count=0, registration_required=True, **program_kw)
    lessons = [{"title": f"Lesson {i + 1}", "lessonType": "text", "content": content} for i, content in enumerate(lessons_content)]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "Module 1", "lessons": lessons}]})
    assert res.status_code == 200, res.get_json()
    return pid, res.get_json()["data"]["modules"][0]


def _rules(client, h, pid, rules, apply_to=None, **extra):
    from app.extensions import db
    from app.models.learning import LearningProgram

    program = db.session.get(LearningProgram, pid)
    payload = _base_payload(program.primary_instructor.slug, status="published", registrationRequired=True,
                            completionRules=rules, **extra)
    if apply_to:
        payload["completionRulesApplyTo"] = apply_to
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json=payload)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _complete(client, learner, eid, lesson_id):
    return client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{lesson_id}/complete", headers=learner)


def _me(client, learner, eid):
    data = client.get("/api/v1/learning-enrollments/me", headers=learner).get_json()["data"]
    items = data["items"] if isinstance(data, dict) else data
    return next(e for e in items if e["id"] == eid)


def test_assignment_drafts_submission_review_and_resubmission(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, [[{"type": "paragraph", "text": "Read"}, _assignment()]])
    lesson_id = module["lessons"][0]["id"]
    learner, _ = _member(client, "writer@example.invalid")
    eid = _enroll(client, pid, learner)
    url = f"/api/v1/learning-enrollments/{eid}/lessons/{lesson_id}/assignments/reflect-plan"
    view = client.get(url, headers=learner).get_json()["data"]
    assert view["status"] is None and view["assignment"]["minWords"] == 5 and view["canEdit"] is True
    assert client.put(url, headers=learner, json={"body": "Draft words"}).get_json()["data"]["status"] == "draft"
    # Staff never see drafts; submissions are explicit.
    assert client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"] == []
    short = client.post(url + "/submit", headers=learner, json={"body": "Too short"})
    assert short.status_code == 422 and short.get_json()["error"]["code"] == "too_short"
    body = "Week one I will map my network and ask two people for feedback."
    sub = client.post(url + "/submit", headers=learner, json={"body": body})
    assert sub.status_code == 200 and sub.get_json()["data"]["assignment"]["status"] == "submitted"
    assert client.put(url, headers=learner, json={"body": "edit"}).get_json()["error"]["code"] == "awaiting_review"
    # Privacy: another learner, anonymous visitors and non-staff accounts see nothing.
    other, _ = _member(client, "nosy@example.invalid")
    assert client.get(url, headers=other).status_code == 404
    assert client.get(url).status_code == 401
    listing = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"]
    assert len(listing) == 1 and "body" not in listing[0] and listing[0]["learnerEmail"] == "writer@example.invalid"
    sid = listing[0]["id"]
    assert client.get(f"/api/v1/learning/admin/submissions/{sid}", headers=other).status_code == 403
    assert client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=other, json={"decision": "passed"}).status_code == 403
    detail = client.get(f"/api/v1/learning/admin/submissions/{sid}", headers=h).get_json()["data"]
    assert detail["body"] == body and detail["assignment"]["title"] == "Your 30-day plan"
    assert client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "great"}).status_code == 422
    reviewed = client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h,
                           json={"decision": "needs_revision", "feedback": "Add a measurable goal."})
    assert reviewed.status_code == 200 and reviewed.get_json()["data"]["status"] == "needs_revision"
    mine = client.get(url, headers=learner).get_json()["data"]
    assert mine["feedback"] == "Add a measurable goal." and mine["canEdit"] is True
    # Resubmission is a new revision, starting from the previous answer.
    draft2 = client.put(url, headers=learner, json={"body": body + " I will meet 5 people."}).get_json()["data"]
    assert draft2["revision"] == 2 and draft2["status"] == "draft"
    client.post(url + "/submit", headers=learner, json={})
    sid2 = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"][0]["id"]
    assert sid2 != sid
    assert client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "passed"}).get_json()["error"]["code"] == "not_latest"
    client.post(f"/api/v1/learning/admin/submissions/{sid2}/review", headers=h, json={"decision": "passed", "feedback": "Well done."})
    final = client.get(url, headers=learner).get_json()["data"]
    assert final["passed"] is True and final["canEdit"] is False and len(final["history"]) == 2
    assert client.put(url, headers=learner, json={"body": "more"}).get_json()["error"]["code"] == "already_passed"
    states = client.get(f"/api/v1/learning-enrollments/{eid}/assignments", headers=learner).get_json()["data"]
    assert states[0]["passed"] is True and states[0]["feedback"] == "Well done."
    export = client.get("/api/v1/account/export", headers=learner).get_json()
    assert "I will meet 5 people" in str(export) and "measurable goal" in str(export)  # her answers and feedback
    assert "reviewer_id" not in str(export)


def test_resubmission_can_be_closed_and_blocks_are_limited(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, [[_assignment(allowResubmission=False, minWords=None)]])
    lesson_id = module["lessons"][0]["id"]
    learner, _ = _member(client, "once@example.invalid")
    eid = _enroll(client, pid, learner)
    url = f"/api/v1/learning-enrollments/{eid}/lessons/{lesson_id}/assignments/reflect-plan"
    client.post(url + "/submit", headers=learner, json={"body": "One go"})
    sid = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"][0]["id"]
    client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "not_passed"})
    assert client.put(url, headers=learner, json={"body": "again"}).get_json()["error"]["code"] == "resubmission_closed"
    four = [_assignment(id=f"a{i}") for i in range(4)]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h,
                     json={"modules": [{"title": "M", "lessons": [{"title": "L", "lessonType": "text", "content": four}]}]})
    assert res.status_code == 422


def test_completion_rules_gate_completion_and_a_review_can_issue_the_certificate(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning_certificate import LearningCertificate
    from app.models.learning_enrollment import LearningEnrollment

    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, [[{"type": "paragraph", "text": "x"}, _quiz(required=True)], [_assignment(minWords=None)]],
                          certificate_enabled=True)
    _rules(client, h, pid, {"requireAllLessons": True, "requireLessonQuizzes": True, "requireAssignmentsPassed": True})
    l1, l2 = (l["id"] for l in module["lessons"])
    learner, _ = _member(client, "rules@example.invalid")
    eid = _enroll(client, pid, learner)
    _complete(client, learner, eid, l1)
    _complete(client, learner, eid, l2)
    me = _me(client, learner, eid)
    assert me["completed_at"] is None  # lessons alone are no longer enough
    labels = {r["key"].split(":")[0]: r["met"] for r in me["completion_requirements"]}
    assert labels == {"lessons": True, "quiz": False, "assignment": False}
    s = _start(client, learner, eid, scope="lesson", lessonId=l1).get_json()["data"]
    _submit(client, learner, eid, s["sessionId"], ALL_RIGHT)
    client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{l2}/assignments/reflect-plan/submit", headers=learner, json={"body": "My answer"})
    assert _me(client, learner, eid)["completed_at"] is None  # submitted, not yet passed
    sid = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"][0]["id"]
    client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "passed"})
    db.session.expire_all()
    enrollment = db.session.get(LearningEnrollment, eid)
    assert enrollment.completed_at is not None  # the reviewer's pass completed the course
    assert LearningCertificate.query.filter_by(enrollment_id=eid, status="active").count() == 1


def test_rule_changes_never_reach_completed_learners_and_are_explicit_for_others(client, app, editor_token):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment

    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, [[{"type": "paragraph", "text": "x"}], [_assignment(minWords=None)]])
    l1, l2 = (l["id"] for l in module["lessons"])
    done, _ = _member(client, "done@example.invalid")
    midway, _ = _member(client, "midway@example.invalid")
    e_done, e_mid = _enroll(client, pid, done), _enroll(client, pid, midway)
    _complete(client, done, e_done, l1)
    _complete(client, done, e_done, l2)
    _complete(client, midway, e_mid, l1)
    assert _me(client, done, e_done)["completed_at"] is not None
    # New rule, kept away from current learners (the default).
    _rules(client, h, pid, {"requireAllLessons": True, "requireAssignmentsSubmitted": True})
    late, _ = _member(client, "late@example.invalid")
    e_late = _enroll(client, pid, late)
    _complete(client, midway, e_mid, l2)
    _complete(client, late, e_late, l1)
    _complete(client, late, e_late, l2)
    db.session.expire_all()
    assert db.session.get(LearningEnrollment, e_done).completed_at is not None  # untouched
    assert db.session.get(LearningEnrollment, e_mid).completed_at is not None  # finished on the rules she had
    assert db.session.get(LearningEnrollment, e_late).completed_at is None  # joined after: new rules
    # Applying to unfinished learners moves them explicitly; loosening completes the qualified.
    _rules(client, h, pid, {"requireAllLessons": True}, apply_to="unfinished_learners")
    db.session.expire_all()
    assert db.session.get(LearningEnrollment, e_late).completed_at is not None
    from app.models.learning import LearningProgram

    slug = db.session.get(LearningProgram, pid).primary_instructor.slug
    bad = client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json=_base_payload(
        slug, status="published", completionRules={"requireAllLessons": False}))
    assert bad.status_code == 422 and "at least one requirement" in bad.get_json()["error"]["message"]


def test_sequential_unlocking_is_enforced_by_the_server(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, module = _course(client, app, h, [
        [{"type": "paragraph", "text": "ONE"}],
        [{"type": "paragraph", "text": "TWO"}, _quiz(), _assignment(minWords=None)],
        [{"type": "paragraph", "text": "THREE"}],
    ])
    l1, l2, l3 = (l["id"] for l in module["lessons"])
    learner, _ = _member(client, "steps@example.invalid")
    eid = _enroll(client, pid, learner)
    # Off by default: everything open.
    assert _me(client, learner, eid)["locked_lesson_ids"] == []
    _rules(client, h, pid, None, sequentialUnlock="lessons")
    me = _me(client, learner, eid)
    assert me["locked_lesson_ids"] == [l2, l3] and me["sequential_unlock"] == "lessons"
    cur = client.get(f"/api/v1/learning-enrollments/{eid}/curriculum", headers=learner).get_json()["data"][0]["lessons"]
    assert cur[1]["locked"] is True and "content" not in cur[1] and "TWO" not in str(cur) and "Lesson 1" in cur[1]["locked_reason"]
    blocked = _complete(client, learner, eid, l2)
    assert blocked.status_code == 409 and blocked.get_json()["error"]["code"] == "lesson_locked"
    assert _start(client, learner, eid, scope="lesson", lessonId=l2).status_code == 409
    assert client.get(f"/api/v1/learning-enrollments/{eid}/lessons/{l2}/assignments/reflect-plan", headers=learner).status_code == 409
    _complete(client, learner, eid, l1)
    assert _me(client, learner, eid)["locked_lesson_ids"] == [l3]
    assert _start(client, learner, eid, scope="lesson", lessonId=l2).status_code == 201
    # Completing a lesson never unlocks by itself being opened: visiting is not completing.
    client.post(f"/api/v1/learning-enrollments/{eid}/lessons/{l2}/visit", headers=learner)
    assert _me(client, learner, eid)["locked_lesson_ids"] == [l3]


def test_module_unlocking_waits_for_required_module_assessment(client, app, editor_token):  # noqa: F811
    from tests.test_learning_expansion_phase6 import _q

    h = auth_headers(editor_token)
    pid, _ = _make_program(app, lesson_count=0, registration_required=True)
    modules = [
        {"title": "Part A", "lessons": [{"title": "A1", "lessonType": "text", "content": [{"type": "paragraph", "text": "a"}]}],
         "assessment": {"title": "Part A check", "required": True, "questions": [_q("m1")]}},
        {"title": "Part B", "lessons": [{"title": "B1", "lessonType": "text", "content": [{"type": "paragraph", "text": "b"}]}]},
    ]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": modules})
    data = res.get_json()["data"]["modules"]
    a1, b1, mod_a = data[0]["lessons"][0]["id"], data[1]["lessons"][0]["id"], data[0]["id"]
    _rules(client, h, pid, {"requireAllLessons": True, "requireModuleAssessments": True}, sequentialUnlock="modules")
    learner, _ = _member(client, "modules@example.invalid")
    eid = _enroll(client, pid, learner)
    _complete(client, learner, eid, a1)
    assert _me(client, learner, eid)["locked_lesson_ids"] == [b1]  # module A done but its assessment not passed
    s = _start(client, learner, eid, scope="module", moduleId=mod_a).get_json()["data"]
    _submit(client, learner, eid, s["sessionId"], {"m1": ["b"]})
    assert _me(client, learner, eid)["locked_lesson_ids"] == []
