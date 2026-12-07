"""Batch D3c: the remaining partner editor gaps.

Final assessments and completion rules through the partner API and import,
partner file management (rename / delete with reference checks), the
approval hash covering every partner-editable part, and learners keeping
access to a published partner course that WSF reopened for revisions.

Two FICTIONAL partners (Fictional Academy ..., example.test people) are used
throughout; nothing here touches a real organization, course or learner."""
import io

import pytest

from tests.batch_d_helpers import register
from tests.test_learning_cms import _base_payload, instructor_slug  # noqa: F401  (fixture)
from tests.test_partner_content_d3a import (COM, P, STUDIO, _curriculum, _draft, _media, _member, _partner,
                                            _program, _submit)

LE = "/api/v1/learning-enrollments"

QUESTIONS = [
    {"id": "q1", "prompt": "Fictional single?", "kind": "single", "points": 2, "explanation": "Because.",
     "options": [{"id": "a", "text": "Yes", "correct": True}, {"id": "b", "text": "No"}]},
    {"id": "q2", "prompt": "Fictional multiple?", "kind": "multiple",
     "options": [{"id": "a", "text": "One", "correct": True}, {"id": "b", "text": "Two", "correct": True},
                 {"id": "c", "text": "Three"}]},
    {"id": "q3", "prompt": "Fictional statement is true.", "kind": "true_false",
     "options": [{"id": "true", "text": "True", "correct": True}, {"id": "false", "text": "False"}]},
    {"id": "q4", "prompt": "What should she do?", "kind": "single", "scenario": "A fictional workplace scenario.",
     "options": [{"id": "a", "text": "Ask", "correct": True}, {"id": "b", "text": "Wait"}]},
]


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def two(client, app, admin):
    a, b = _partner(client, app, admin), _partner(client, app, admin)
    a["editor"], b["editor"] = _member(client, app, admin, a), _member(client, app, admin, b)
    return a, b


def _patch(client, partner, pid, body):
    return client.patch(f"{P}/{partner['partner_id']}/programs/{pid}", json=body, headers=partner["editor"]["headers"])


# --- D3C.1 final assessment ----------------------------------------------------------------------

def test_partner_edits_final_assessment_within_limits(client, app, two):
    a, b = two
    pid = _draft(client, a)["id"]
    r = _patch(client, a, pid, {"finalAssessment": QUESTIONS, "finalAssessmentRequired": True,
                                "finalAssessmentPassingScore": 80,
                                "finalAssessmentSettings": {"maxAttempts": 3, "showExplanations": "after_submit"}})
    assert r.status_code == 200, r.get_json()
    p = _program(pid)
    assert [q["kind"] for q in p.final_assessment] == ["single", "multiple", "true_false", "single"]
    assert p.final_assessment[3]["scenario"] == "A fictional workplace scenario."
    assert p.final_assessment[0]["points"] == 2 and p.final_assessment[0]["explanation"] == "Because."
    assert p.final_assessment_required is True and p.final_assessment_passing_score == 80
    assert p.final_assessment_settings.get("maxAttempts") == 3
    # The partner sees its own answer key (it wrote it) ...
    detail = client.get(f"{P}/{a['partner_id']}/programs/{pid}", headers=a["editor"]["headers"]).get_json()["data"]
    assert detail["final_assessment"][0]["options"][0]["correct"] is True
    # ... another partner sees nothing at all.
    assert client.get(f"{P}/{b['partner_id']}/programs/{pid}", headers=b["editor"]["headers"]).status_code == 404
    assert _patch(client, b, pid, {"finalAssessment": []}).status_code == 404
    # Validation limits are the Studio limits.
    too_many = [{**QUESTIONS[0], "id": f"q{i}"} for i in range(200)]
    r = _patch(client, a, pid, {"finalAssessment": too_many})
    assert r.status_code == 422
    r = _patch(client, a, pid, {"finalAssessmentPassingScore": 150})
    assert r.status_code == 422
    # Optional again, then removed: "required" never stays on without questions.
    assert _patch(client, a, pid, {"finalAssessment": []}).status_code == 200
    assert _program(pid).final_assessment_required is False


def test_partner_cannot_enable_certificates_or_touch_attempts(client, app, two):
    a, _ = two
    pid = _draft(client, a)["id"]
    for field in ("certificateEnabled", "certificateTitle", "certificateSignatoryName", "completionRulesApplyTo"):
        r = _patch(client, a, pid, {field: True})
        assert r.status_code == 422 and r.get_json()["error"]["code"] == "field_not_allowed", field
    assert _program(pid).certificate_enabled is False
    # No partner route exposes learner attempts or submissions.
    for path in ("assessment-attempts", "submissions", "enrollments"):
        r = client.get(f"{P}/{a['partner_id']}/programs/{pid}/{path}", headers=a["editor"]["headers"])
        assert r.status_code in (404, 405), path
    assert client.get(f"{STUDIO}/{pid}/assessment-attempts", headers=a["editor"]["headers"]).status_code == 403


def test_partner_import_keeps_final_assessment_and_completion_rules(client, app, two):
    a, _ = two
    doc = {"format": "wsf-program", "version": 1,
           "program": {"title": "Fictional Imported Assessed Course",
                       "finalAssessment": {"questions": QUESTIONS, "required": True, "passingScore": 75},
                       "completionRules": {"requireAllLessons": True, "requireModuleAssessments": True},
                       "completionRulesApplyTo": "unfinished_learners",
                       "certificateEnabled": True},
           "modules": [{"title": "M", "assessment": {"questions": QUESTIONS[:1]},
                        "lessons": [{"title": "L", "lessonType": "text",
                                     "content": [{"type": "paragraph", "text": "Fictional."}]}]}]}
    r = client.post(f"{P}/{a['partner_id']}/programs/import", json={"document": doc}, headers=a["editor"]["headers"])
    assert r.status_code == 201, r.get_json()
    p = _program(r.get_json()["data"]["program"]["id"])
    assert len(p.final_assessment) == 4 and p.final_assessment_required and p.final_assessment_passing_score == 75
    assert p.completion_rules["requireModuleAssessments"] is True
    assert p.certificate_enabled is False
    # Invalid rules: a clear refusal, nothing created.
    bad = {**doc, "program": {**doc["program"], "title": "Fictional bad rules",
                              "completionRules": {"requireAllLessons": False}}}
    before = client.get(f"{P}/{a['partner_id']}/programs", headers=a["editor"]["headers"]).get_json()["data"]
    r = client.post(f"{P}/{a['partner_id']}/programs/import", json={"document": bad}, headers=a["editor"]["headers"])
    assert r.status_code == 422
    after = client.get(f"{P}/{a['partner_id']}/programs", headers=a["editor"]["headers"]).get_json()["data"]
    assert len(after) == len(before)


# --- D3C.2 completion rules ------------------------------------------------------------------------

def test_partner_proposes_completion_rules_for_new_learners_only(client, app, two):
    a, _ = two
    pid = _draft(client, a)["id"]
    r = _patch(client, a, pid, {"completionRules": {"requireAllLessons": True, "requireLessonQuizzes": True,
                                                    "requireAssignmentsPassed": True},
                                "sequentialUnlock": "lessons"})
    assert r.status_code == 200, r.get_json()
    p = _program(pid)
    assert p.completion_rules["requireAssignmentsSubmitted"] is True  # implied by "passed"
    assert p.sequential_unlock == "lessons"
    r = _patch(client, a, pid, {"completionRules": {"requireAllLessons": False}})
    assert r.status_code == 422


# --- D3C.5 approval covers every partner-editable part --------------------------------------------

def _approve(client, admin, partner, pid):
    assert _submit(client, partner, pid).status_code == 200
    r = client.post(f"{COM}/reviews/{pid}/approve", json={"notes": "Fictional"}, headers=admin["headers"])
    assert r.status_code == 200, r.get_json()


@pytest.mark.parametrize("change", ["final", "rules", "sequential", "hero", "preview", "transcript", "material",
                                    "module_assessment"])
def test_any_editable_change_invalidates_approval(client, app, admin, two, change):
    from app.extensions import db
    from app.models.learning_material import LearningMaterial
    from app.services.partner_content import content_hash

    a, _ = two
    pid = _draft(client, a)["id"]
    assert _curriculum(client, a, pid).status_code == 200
    _approve(client, admin, a, pid)
    p = _program(pid)
    approved = p.approved_content_hash
    assert approved == content_hash(p)
    lesson = p.modules[0].lessons[0]
    if change == "final":
        p.final_assessment = QUESTIONS[:1]
    elif change == "rules":
        p.completion_rules = {"requireAllLessons": True, "requireLessonQuizzes": True}
    elif change == "sequential":
        p.sequential_unlock = "lessons"
    elif change == "hero":
        p.hero_media_id = _media(a["org_id"], name=f"hero-{pid}")
    elif change == "preview":
        lesson.is_preview = True
    elif change == "transcript":
        lesson.transcript = "Unreviewed fictional transcript."
    elif change == "material":
        db.session.add(LearningMaterial(learning_program_id=pid, title="Fictional sheet", protected_file_path="x.pdf",
                                        original_filename="x.pdf", file_format="pdf", file_size=10))
    elif change == "module_assessment":
        p.modules[0].assessment = {"questions": QUESTIONS[:1]}
    db.session.commit()
    p = _program(pid)
    assert content_hash(p) != approved
    detail = client.get(f"{COM}/reviews/{pid}", headers=admin["headers"]).get_json()["data"]
    assert detail["approvedVersionIsCurrent"] is False
    from app.services.partner_content import publish_blocker

    assert publish_blocker(p) is not None


def test_partner_cannot_edit_after_approval_via_any_route(client, app, admin, two):
    a, _ = two
    pid = _draft(client, a)["id"]
    assert _curriculum(client, a, pid).status_code == 200
    _approve(client, admin, a, pid)
    h = a["editor"]["headers"]
    assert _patch(client, a, pid, {"finalAssessment": QUESTIONS}).status_code == 409
    assert _patch(client, a, pid, {"completionRules": {"requireAllLessons": True}}).status_code == 409
    assert _curriculum(client, a, pid, text="Sneaky").status_code == 409
    up = client.post(f"{P}/{a['partner_id']}/programs/{pid}/materials", headers=h,
                     data={"title": "x", "file": (io.BytesIO(b"%PDF-1.4 fictional"), "x.pdf")},
                     content_type="multipart/form-data")
    assert up.status_code == 409


# --- D3C.3 partner files ---------------------------------------------------------------------------

def _material(pid, title="Fictional worksheet"):
    from app.extensions import db
    from app.models.learning_material import LearningMaterial

    m = LearningMaterial(learning_program_id=pid, title=title, protected_file_path=f"fict/{pid}-{title}.pdf",
                         original_filename="worksheet.pdf", file_format="pdf", file_size=10)
    db.session.add(m)
    db.session.commit()
    return m.id


def test_partner_material_rename_and_guarded_delete(client, app, two):
    a, b = two
    pid = _draft(client, a)["id"]
    mid = _material(pid)
    url = f"{P}/{a['partner_id']}/programs/{pid}/materials/{mid}"
    h = a["editor"]["headers"]
    r = client.patch(url, json={"title": "Fictional renamed"}, headers=h)
    assert r.status_code == 200 and r.get_json()["data"]["title"] == "Fictional renamed"
    assert "protectedFilePath" not in r.get_json()["data"] and "protected_file_path" not in r.get_json()["data"]
    assert client.patch(url, json={"title": "  "}, headers=h).status_code == 422
    # Placed in a lesson: deletion refused, the record stays.
    r = client.put(f"{P}/{a['partner_id']}/programs/{pid}/curriculum", headers=h, json={"modules": [
        {"title": "M", "lessons": [{"title": "L", "lessonType": "text",
                                    "content": [{"type": "material", "materialId": mid}]}]}]})
    assert r.status_code == 200, r.get_json()
    r = client.delete(url, headers=h)
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "in_use"
    # Another partner: not found, whatever the verb.
    other = f"{P}/{b['partner_id']}/programs/{pid}/materials/{mid}"
    assert client.patch(other, json={"title": "x"}, headers=b["editor"]["headers"]).status_code == 404
    assert client.delete(other, headers=b["editor"]["headers"]).status_code == 404
    # A material id from another programme can't be addressed through this one.
    pid_b = _draft(client, b)["id"]
    mid_b = _material(pid_b, "Fictional B sheet")
    assert client.delete(f"{P}/{a['partner_id']}/programs/{pid}/materials/{mid_b}", headers=h).status_code == 404
    # Unplaced: deleted.
    assert client.put(f"{P}/{a['partner_id']}/programs/{pid}/curriculum", headers=h, json={"modules": [
        {"title": "M", "lessons": [{"title": "L", "lessonType": "text",
                                    "content": [{"type": "paragraph", "text": "x"}]}]}]}).status_code == 200
    assert client.delete(url, headers=h).status_code == 200
    # Reporting viewers can't manage files.
    viewer = _member(client, app, register(client, app, role="admin"), a, role="reporting_viewer")
    assert client.patch(f"{P}/{a['partner_id']}/programs/{pid}/materials/{mid}", json={"title": "x"},
                        headers=viewer["headers"]).status_code == 403


def test_partner_media_rename_delete_and_no_storage_paths(client, app, two):
    from app.extensions import db
    from app.models.media import Media

    a, b = two
    own = _media(a["org_id"], name="fict-own-d3c")
    theirs = _media(b["org_id"], name="fict-theirs-d3c")
    wsf = _media(None, name="fict-wsf-d3c")
    h = a["editor"]["headers"]
    listed = client.get(f"{P}/{a['partner_id']}/media", headers=h).get_json()["data"]
    assert [m["id"] for m in listed] == [own]
    for key in ("file_path", "stored_filename", "uploaded_by_id", "organization_id"):
        assert key not in listed[0]
    r = client.patch(f"{P}/{a['partner_id']}/media/{own}", json={"altText": "Fictional alt", "caption": "Cap"},
                     headers=h)
    assert r.status_code == 200 and r.get_json()["data"]["alt_text"] == "Fictional alt"
    assert "file_path" not in r.get_json()["data"]
    assert client.patch(f"{P}/{a['partner_id']}/media/{own}", json={"publicUrl": "/x"}, headers=h).status_code == 422
    for mid in (theirs, wsf):
        assert client.patch(f"{P}/{a['partner_id']}/media/{mid}", json={"altText": "x"}, headers=h).status_code == 404
        assert client.delete(f"{P}/{a['partner_id']}/media/{mid}", headers=h).status_code == 404
    # Referenced (as a cover image): refused without naming where.
    pid = _draft(client, a, heroMediaId=own)["id"]
    r = client.delete(f"{P}/{a['partner_id']}/media/{own}", headers=h)
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "media_in_use"
    assert not r.get_json()["error"].get("details")
    db.session.expire_all()
    assert db.session.get(Media, own) is not None
    assert _patch(client, a, pid, {"heroMediaId": None}).status_code == 200
    assert client.delete(f"{P}/{a['partner_id']}/media/{own}", headers=h).status_code == 200
    db.session.expire_all()
    assert db.session.get(Media, own) is None and db.session.get(Media, theirs) is not None


# --- D3C.4 published course reopened for revision -------------------------------------------------

def test_reopened_course_keeps_existing_learners(client, app, admin, two, instructor_slug):  # noqa: F811
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.people import Organization

    a, _ = two
    pid = _draft(client, a)["id"]
    assert _curriculum(client, a, pid).status_code == 200
    _approve(client, admin, a, pid)
    org = db.session.get(Organization, a["org_id"])
    publish = _base_payload(instructor_slug, title="Fictional Partner Draft", status="published",
                            providerOrganizationSlug=org.slug, overview=[], learningOutcomes=[], audience=[],
                            registrationRequired=True)
    publish.pop("programType")
    r = client.patch(f"{STUDIO}/{pid}", json=publish, headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    slug = _program(pid).slug

    learner = register(client, app)
    r = client.post(LE, json={"program_id": pid}, headers=learner["headers"])
    assert r.status_code == 200, r.get_json()
    eid = r.get_json()["data"]["enrollment"]["id"]
    lesson_id = _program(pid).modules[0].lessons[0].id
    assert client.post(f"{LE}/{eid}/lessons/{lesson_id}/complete", headers=learner["headers"]).status_code == 200

    # WSF withdraws (unpublishes) and reopens it for partner revisions.
    r = client.patch(f"{STUDIO}/{pid}", json={**publish, "status": "draft"}, headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    r = client.post(f"{COM}/reviews/{pid}/request-changes", json={"notes": "Fictional revision"},
                    headers=admin["headers"])
    assert r.status_code == 200

    # Existing learner: course page, curriculum, progress and overview all still work.
    r = client.get(f"/api/v1/learning/{slug}", headers=learner["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["underRevision"] is True
    r = client.get(f"{LE}/{eid}/curriculum", headers=learner["headers"])
    assert r.status_code == 200, r.get_json()
    assert client.post(f"{LE}/{eid}/lessons/{lesson_id}/complete", headers=learner["headers"]).status_code == 200
    mine = client.get(f"{LE}/me", headers=learner["headers"]).get_json()["data"]
    row = next(e for e in mine if e["id"] == eid)
    assert row["program_available"] is True and row["can_access_curriculum"] is True

    # Everyone else: as if it doesn't exist; no new enrolments; not in the catalogue.
    stranger = register(client, app)
    assert client.get(f"/api/v1/learning/{slug}").status_code == 404
    assert client.get(f"/api/v1/learning/{slug}", headers=stranger["headers"]).status_code == 404
    assert client.post(LE, json={"program_id": pid}, headers=stranger["headers"]).status_code == 404
    catalogue = client.get("/api/v1/learning").get_json()["data"]
    assert pid not in [p["id"] for p in catalogue]
    assert client.post(f"/api/v1/learning/lessons/{lesson_id}/knowledge-check", json={"answers": {}},
                       headers=stranger["headers"]).status_code == 404

    # A withdrawn enrolment does not come back through the revision rule.
    db.session.get(LearningEnrollment, eid).status = "withdrawn"
    db.session.commit()
    assert client.get(f"/api/v1/learning/{slug}", headers=learner["headers"]).status_code == 404
    db.session.get(LearningEnrollment, eid).status = "active"
    db.session.commit()

    # The partner revises; republishing needs a fresh approval of the new content.
    assert _patch(client, a, pid, {"subtitle": "Fictional revised subtitle"}).status_code == 200
    r = client.patch(f"{STUDIO}/{pid}", json=publish, headers=admin["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "partner_review_required"
    _approve(client, admin, a, pid)
    r = client.patch(f"{STUDIO}/{pid}", json={**publish, "subtitle": "Fictional revised subtitle"},
                     headers=admin["headers"])
    assert r.status_code == 200, r.get_json()

    # Progress stayed on the same records throughout.
    enrollment = db.session.get(LearningEnrollment, eid)
    db.session.refresh(enrollment)
    assert enrollment.status == "active"
    assert [p.lesson_id for p in enrollment.lesson_progress] == [lesson_id]


def test_archived_or_wsf_unpublished_courses_keep_original_rule(client, app, admin, two):
    from app.extensions import db
    from app.services.learning_access import in_partner_revision

    a, _ = two
    pid = _draft(client, a)["id"]
    p = _program(pid)
    assert in_partner_revision(p) is False  # never published
    import datetime as dt

    p.published_at = dt.datetime.now(dt.timezone.utc)
    db.session.commit()
    assert in_partner_revision(_program(pid)) is True
    p = _program(pid)
    p.status = "archived"
    p.archived_at = dt.datetime.now(dt.timezone.utc)
    db.session.commit()
    assert in_partner_revision(_program(pid)) is False
    p = _program(pid)
    p.status, p.archived_at, p.review_status = "draft", None, None  # a WSF-owned programme
    db.session.commit()
    assert in_partner_revision(_program(pid)) is False
