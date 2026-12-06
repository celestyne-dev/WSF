"""Hardening Batch C (C1/C2): learning privacy, data minimisation and cleanup."""
from datetime import datetime, timedelta, timezone

from app.extensions import db
from tests.test_guest_checkout import protected_root  # noqa: F401
from tests.test_learning_cms import editor_token  # noqa: F401
from tests.test_learning_expansion_phase6 import ALL_RIGHT, _put, _q, _quiz, _setup, _start, _submit


def test_abandoned_attempt_drops_its_autosaved_answers(client, app, editor_token):  # noqa: F811
    from app.models.learning_assessment import LearningAssessmentSession

    h, pid, module, learner, eid = _setup(client, app, editor_token)
    lesson = module["lessons"][0]
    ident = {"scope": "lesson", "lessonId": lesson["id"]}
    s = _start(client, learner, eid, **ident).get_json()["data"]
    saved = client.put(f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{s['sessionId']}",
                       headers=learner, json={"answers": {"q1": ["b"]}})
    assert saved.status_code == 200, saved.get_json()
    assert db.session.get(LearningAssessmentSession, s["sessionId"]).draft_answers == {"q1": ["b"]}
    changed = _quiz(questions=[_q("q1", correct="a"), _q("q2", correct="c", points=3), _quiz()["questions"][2]])
    content = [b if b["type"] != "quiz" else changed for b in lesson["content"]]
    assert _put(client, h, pid, [{"id": module["id"], "title": "Module 1", "lessons": [
        {"id": lesson["id"], "title": "Lesson 1", "lessonType": "text", "content": content},
        {"id": module["lessons"][1]["id"], "title": "Lesson 2", "lessonType": "text"}]}]).status_code == 200
    assert _submit(client, learner, eid, s["sessionId"], ALL_RIGHT).status_code == 409
    db.session.expire_all()
    row = db.session.get(LearningAssessmentSession, s["sessionId"])
    assert row.status == "abandoned" and row.draft_answers is None
    # The same happens when the learner simply starts again on the new version.
    s2 = _start(client, learner, eid, **ident).get_json()["data"]
    client.put(f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{s2['sessionId']}",
               headers=learner, json={"answers": {"q1": ["a"]}})
    changed2 = _quiz(questions=[_q("q1", correct="b"), _q("q2", correct="c", points=3), _quiz()["questions"][2]])
    content2 = [b if b["type"] != "quiz" else changed2 for b in lesson["content"]]
    _put(client, h, pid, [{"id": module["id"], "title": "Module 1", "lessons": [
        {"id": lesson["id"], "title": "Lesson 1", "lessonType": "text", "content": content2},
        {"id": module["lessons"][1]["id"], "title": "Lesson 2", "lessonType": "text"}]}])
    s3 = _start(client, learner, eid, **ident).get_json()["data"]
    assert s3["sessionId"] != s2["sessionId"]
    db.session.expire_all()
    old = db.session.get(LearningAssessmentSession, s2["sessionId"])
    assert old.status == "abandoned" and old.draft_answers is None


def test_expired_learning_material_links_are_cleaned_up(client, app, editor_token, protected_root):  # noqa: F811
    from app.models.learning_material import LearningMaterialToken
    from app.services import retention
    from tests.test_learning_enrollments import _make_program
    from tests.test_learning_expansion_phase4 import _access, _download, _enroll, _place, _upload
    from tests.test_guest_checkout import _member
    from tests.conftest import auth_headers

    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app, registration_required=True)
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _place(app, lesson_id, mid)
    learner, _ = _member(client, "tokens-c2@example.invalid")
    _enroll(client, program_id, learner)
    old, recent, live = (_access(client, lesson_id, mid, learner) for _ in range(3))
    assert all(r.status_code == 200 for r in (old, recent, live))
    now = datetime.now(timezone.utc)
    tokens = LearningMaterialToken.query.order_by(LearningMaterialToken.id).all()
    tokens[0].expires_at = now - timedelta(days=31)  # expired more than 30 days ago -> deleted
    tokens[1].expires_at = now - timedelta(days=29)  # expired recently -> kept for now
    db.session.commit()
    assert retention._learning_material_tokens(now, retention.get_retention_settings(), dry_run=False) == 1
    db.session.commit()
    assert LearningMaterialToken.query.count() == 2
    assert _download(client, live).status_code == 200  # live links untouched
    assert ("learning_material_tokens", retention._learning_material_tokens) in retention.RULES


def _learner_world(client, app, editor_token, email):  # noqa: F811
    """One learner with every Learning record: enrolment, progress, quiz
    session + attempt, assignment submission with feedback, audio position,
    material link, certificate."""
    import json
    from datetime import datetime, timezone

    from app.models.learning_certificate import LearningCertificate
    from app.models.learning_enrollment import LearningEnrollment, LearningMediaPosition
    from tests.conftest import auth_headers
    from tests.test_guest_checkout import _member
    from tests.test_learning_expansion_phase4 import _access, _enroll, _upload
    from tests.test_learning_expansion_phase7 import _assignment, _course

    h = auth_headers(editor_token)
    quiz = _quiz()
    pid, module = _course(client, app, h, [[{"type": "paragraph", "text": "Read"}, quiz], [{"type": "paragraph", "text": "Write"}, _assignment()]])
    l1, l2 = (lesson["id"] for lesson in module["lessons"])
    mid = _upload(client, h, pid).get_json()["data"]["id"]
    from app.models.learning import LearningLesson
    lesson = db.session.get(LearningLesson, l2)
    lesson.content = [*lesson.content, {"type": "material", "materialId": mid, "label": "", "note": "", "public": False}]
    db.session.commit()
    learner, uid = _member(client, email)
    eid = _enroll(client, pid, learner)
    s = _start(client, learner, eid, scope="lesson", lessonId=l1).get_json()["data"]
    assert _submit(client, learner, eid, s["sessionId"], {"q1": ["a"], "q2": ["c"], "q3": ["a"]}).status_code == 200
    _start(client, learner, eid, scope="lesson", lessonId=l1)  # an open attempt
    url = f"/api/v1/learning-enrollments/{eid}/lessons/{l2}/assignments/reflect-plan"
    assert client.post(url + "/submit", headers=learner, json={"body": "Week one I will map my network and ask for help."}).status_code == 200
    sid = client.get(f"/api/v1/learning/admin/programs/{pid}/submissions", headers=h).get_json()["data"][0]["id"]
    client.post(f"/api/v1/learning/admin/submissions/{sid}/review", headers=h, json={"decision": "needs_revision", "feedback": "Add a goal."})
    assert _access(client, l2, mid, learner).status_code == 200
    enrollment = db.session.get(LearningEnrollment, eid)
    db.session.add(LearningMediaPosition(enrollment_id=eid, lesson_id=l2, block_id="audio-1", position_seconds=42))
    cert = LearningCertificate(learning_program_id=pid, enrollment_id=eid, user_id=uid, recipient_name="M B",
                               certificate_number=f"WSF-{eid}-T", program_title="Course", issuer_name="WSF",
                               completed_at=datetime.now(timezone.utc))
    db.session.add(cert)
    db.session.commit()
    _ = enrollment, json
    return {"pid": pid, "eid": eid, "uid": uid, "learner": learner, "cert": cert.public_id, "mid": mid, "h": h}


def test_learning_export_is_complete_and_never_leaks(client, app, editor_token, protected_root):  # noqa: F811
    import json

    from app.models.learning_material import LearningMaterial
    from app.models.user import User
    from app.services.account_privacy import build_export

    mine = _learner_world(client, app, editor_token, "exporter-c2@example.invalid")
    other = _learner_world(client, app, editor_token, "someone-else-c2@example.invalid")
    data = build_export(db.session.get(User, mine["uid"]))
    text = json.dumps(data)
    (enrollment,) = data["learning_enrollments"]
    assert enrollment["lesson_progress"] is not None and enrollment["media_positions"][0]["position_seconds"] == 42
    assert len(enrollment["assessment_attempts"]) == 1 and enrollment["assessment_sessions"]
    (submission,) = enrollment["assignment_submissions"]
    assert submission["feedback"] == "Add a goal." and "reviewer_id" not in submission
    assert data["learning_certificates"][0]["public_id"] == mine["cert"]
    # Never: answer keys, explanations, another learner, tokens, protected paths.
    for forbidden in ("correctOptionIds", "explanation", "\"correct\": true, \"text\"", "token_hash",
                      "someone-else-c2", other["cert"], "protected_file_path"):
        assert forbidden not in text, forbidden
    path = db.session.get(LearningMaterial, mine["mid"]).protected_file_path
    assert path and path not in text
    assert all(e["id"] != other["eid"] for e in data["learning_enrollments"])
    # Through the API too (the learner's own token).
    res = client.get("/api/v1/account/export", headers=mine["learner"])
    assert res.status_code == 200 and "correctOptionIds" not in res.get_data(as_text=True)


def test_account_deletion_leaves_no_learning_orphans(client, app, editor_token, protected_root):  # noqa: F811
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import text as sql

    from app.models.learning_material import LearningMaterial
    from app.models.user import User
    from app.services import account_privacy as svc
    from tests.test_account_privacy import _request_deletion

    leaver = _learner_world(client, app, editor_token, "leaver-c2@example.invalid")
    stayer = _learner_world(client, app, editor_token, "stayer-c2@example.invalid")
    token = leaver["learner"]["Authorization"].split(" ", 1)[1]
    assert _request_deletion(client, token)[0].status_code in (200, 202)
    assert client.get(f"/api/v1/certificates/verify/{leaver['cert']}").status_code == 200  # still during grace
    db.session.get(User, leaver["uid"]).deletion_scheduled_for = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()
    assert svc.purge_due()["purged"] == 1
    for table in ("learning_enrollments", "learning_lesson_progress", "learning_media_positions",
                  "learning_assessment_sessions", "learning_assessment_attempts", "learning_assignment_submissions",
                  "learning_certificates"):
        col = "id" if table == "learning_enrollments" else "enrollment_id"
        n = db.session.execute(sql(f"SELECT count(*) FROM {table} WHERE {col} = :e"), {"e": leaver["eid"]}).scalar()
        assert n == 0, table
        kept = db.session.execute(sql(f"SELECT count(*) FROM {table} WHERE {col} = :e"), {"e": stayer["eid"]}).scalar()
        assert kept >= (0 if table == "learning_lesson_progress" else 1), table
    assert db.session.execute(sql("SELECT count(*) FROM learning_material_tokens WHERE user_id = :u"), {"u": leaver["uid"]}).scalar() == 0
    # Public verification ends; the other learner's certificate still verifies.
    assert client.get(f"/api/v1/certificates/verify/{leaver['cert']}").status_code == 404
    assert client.get(f"/api/v1/certificates/verify/{stayer['cert']}").status_code == 200
    # Course content and its protected file stay (they belong to the course).
    material = db.session.get(LearningMaterial, leaver["mid"])
    assert material is not None and material.protected_file_path


def test_abandon_cleanup_never_touches_resume_or_completed_history(client, app, editor_token):  # noqa: F811
    """The answer cleanup fires only when the questions changed under an open
    attempt. An unchanged open attempt resumes with its answers, and earlier
    graded attempts keep their score and status."""
    from app.models.learning_assessment import LearningAssessmentSession
    from app.models.learning_enrollment import LearningAssessmentAttempt

    h, pid, module, learner, eid = _setup(client, app, editor_token)
    lesson = module["lessons"][0]
    ident = {"scope": "lesson", "lessonId": lesson["id"]}
    first = _start(client, learner, eid, **ident).get_json()["data"]
    assert _submit(client, learner, eid, first["sessionId"], ALL_RIGHT).status_code == 200
    db.session.expire_all()
    graded = [(a.id, a.score, a.passed) for a in LearningAssessmentAttempt.query.filter_by(enrollment_id=eid).all()]
    assert graded

    # Resume: same attempt, answers intact.
    s = _start(client, learner, eid, **ident).get_json()["data"]
    client.put(f"/api/v1/learning-enrollments/{eid}/assessments/sessions/{s['sessionId']}", headers=learner,
               json={"answers": {"q1": ["b"]}})
    again = _start(client, learner, eid, **ident).get_json()["data"]
    assert again["sessionId"] == s["sessionId"]
    db.session.expire_all()
    assert db.session.get(LearningAssessmentSession, s["sessionId"]).draft_answers == {"q1": ["b"]}

    # Questions change -> only the open attempt is abandoned and emptied.
    changed = _quiz(questions=[_q("q1", correct="a"), _q("q2", correct="c", points=3), _quiz()["questions"][2]])
    content = [b if b["type"] != "quiz" else changed for b in lesson["content"]]
    _put(client, h, pid, [{"id": module["id"], "title": "Module 1", "lessons": [
        {"id": lesson["id"], "title": "Lesson 1", "lessonType": "text", "content": content},
        {"id": module["lessons"][1]["id"], "title": "Lesson 2", "lessonType": "text"}]}])
    _start(client, learner, eid, **ident)
    db.session.expire_all()
    assert db.session.get(LearningAssessmentSession, s["sessionId"]).status == "abandoned"
    assert db.session.get(LearningAssessmentSession, first["sessionId"]).status == "submitted"
    assert graded == [(a.id, a.score, a.passed) for a in LearningAssessmentAttempt.query.filter_by(enrollment_id=eid).all()]
