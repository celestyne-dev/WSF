"""Phase 2: public vs registration-required free courses, and free previews.

- Existing courses keep their behaviour (registration_required false via the
  migration / explicit fixture); new free courses default to registration
  required.
- The public detail payload carries lesson bodies only for public courses
  and for explicitly flagged preview lessons; everything else is an outline.
- Knowledge-check answers never leave the server in public payloads.
- Free enrollment never involves payment; paid/Circle rules are unchanged.
"""
import pytest

from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401

SECRET = "PROTECTED LESSON BODY"
PREVIEW = "PREVIEW LESSON BODY"
KC = {"type": "knowledgeCheck", "title": "Check", "questions": [
    {"id": "k1", "prompt": "Pick B", "kind": "single", "explanation": "Because B.",
     "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B", "correct": True}]}]}


def _course(client, h, instructor, preview=True, **overrides):
    res = client.post("/api/v1/learning/admin/programs", json=_base_payload(instructor, **overrides), headers=h)
    assert res.status_code == 201, res.get_json()
    pid = res.get_json()["data"]["id"]
    cur = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M1", "lessons": [
        {"title": "Preview lesson", "lessonType": "text", "isPreview": preview, "content": [{"type": "paragraph", "text": PREVIEW}, KC]},
        {"title": "Locked lesson", "lessonType": "text", "content": [{"type": "paragraph", "text": SECRET}]},
    ]}]})
    assert cur.status_code == 200, cur.get_json()
    return pid, [l["id"] for l in cur.get_json()["data"]["modules"][0]["lessons"]]


def _publish(client, h, instructor, pid, **overrides):
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor, status="published", **overrides), headers=h)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _learner(client, email="learner-p2@example.com"):
    client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret1", "first_name": "Lea", "last_name": "Rner"})
    return auth_headers(client.post("/api/v1/auth/login", json={"email": email, "password": "supersecret1"}).get_json()["data"]["access_token"])


def test_new_free_courses_default_to_registration_required(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _ = _course(client, h, instructor_slug)
    data = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]
    assert data["registration_required"] is True
    # Omitted on update = kept; explicit false = public.
    assert _publish(client, h, instructor_slug, pid)["registration_required"] is True
    assert _publish(client, h, instructor_slug, pid, registrationRequired=False)["registration_required"] is False


def test_existing_public_course_is_unchanged(client, app, editor_token, instructor_slug):  # noqa: F811
    """A course with registration_required false (every pre-upgrade course)
    is fully readable anonymously, exactly as before."""
    h = auth_headers(editor_token)
    pid, _ = _course(client, h, instructor_slug, preview=False, registrationRequired=False)
    slug = _publish(client, h, instructor_slug, pid)["slug"]
    res = client.get(f"/api/v1/learning/{slug}")
    body = res.get_json()["data"]
    assert body["lessonsPublic"] is True and body["registrationRequired"] is False and body["viewerCanAccess"] is True
    assert SECRET in str(body["modules"]) and PREVIEW in str(body["modules"])
    assert "'correct'" not in str(body["modules"])  # answers stripped as before


def test_registration_required_course_shows_outline_and_previews_only(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (preview_id, locked_id) = _course(client, h, instructor_slug)
    slug = _publish(client, h, instructor_slug, pid)["slug"]
    res = client.get(f"/api/v1/learning/{slug}")
    assert res.headers["Cache-Control"] == "private, no-store"
    body = res.get_json()["data"]
    assert body["lessonsPublic"] is False and body["registrationRequired"] is True and body["viewerCanAccess"] is False
    lessons = {l["id"]: l for l in body["modules"][0]["lessons"]}
    assert lessons[preview_id]["isPreview"] is True and lessons[preview_id]["contentAvailable"] is True
    assert PREVIEW in str(lessons[preview_id]["content"])
    assert lessons[locked_id]["contentAvailable"] is False and "content" not in lessons[locked_id]
    assert SECRET not in str(body)
    kc = next(b for b in lessons[preview_id]["content"] if b["type"] == "knowledgeCheck")
    assert all("correct" not in o for q in kc["questions"] for o in q["options"])
    assert "explanation" not in str(kc)
    assert body.get("final_assessment") in (None, [])  # never in a public payload


def test_knowledge_check_open_on_previews_only(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (preview_id, locked_id) = _course(client, h, instructor_slug)
    _publish(client, h, instructor_slug, pid)
    ok = client.post(f"/api/v1/learning/lessons/{preview_id}/knowledge-check", json={"answers": {"k1": ["b"]}})
    assert ok.status_code == 200
    denied = client.post(f"/api/v1/learning/lessons/{locked_id}/knowledge-check", json={"answers": {}})
    assert denied.status_code == 403


def test_free_enrollment_needs_an_account_but_never_payment(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (_preview, locked_id) = _course(client, h, instructor_slug)
    slug = _publish(client, h, instructor_slug, pid)["slug"]
    assert client.post("/api/v1/learning-enrollments", json={"program_id": pid}).status_code == 401
    learner = _learner(client)
    assert client.get(f"/api/v1/learning/{slug}", headers=learner).get_json()["data"]["viewerCanAccess"] is True
    first = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner)
    assert first.status_code in (200, 201), first.get_json()
    enrollment_id = first.get_json()["data"]["enrollment"]["id"]
    again = client.post("/api/v1/learning-enrollments", json={"program_id": pid}, headers=learner)
    assert again.get_json()["data"]["enrollment"]["id"] == enrollment_id  # idempotent
    cur = client.get(f"/api/v1/learning-enrollments/{enrollment_id}/curriculum", headers=learner)
    assert cur.status_code == 200 and cur.headers["Cache-Control"] == "private, no-store"
    assert SECRET in str(cur.get_json()["data"])
    done = client.post(f"/api/v1/learning-enrollments/{enrollment_id}/lessons/{locked_id}/complete", headers=learner)
    assert done.status_code == 200


@pytest.mark.parametrize("access", ["circle_only", "external"])
def test_previews_on_other_access_types(client, app, editor_token, instructor_slug, access):  # noqa: F811
    h = auth_headers(editor_token)
    extra = {"externalUrl": "https://example.org/course"} if access == "external" else {}
    pid, (preview_id, locked_id) = _course(client, h, instructor_slug, accessType=access, **extra)
    slug = _publish(client, h, instructor_slug, pid, accessType=access, **extra)["slug"]
    body = client.get(f"/api/v1/learning/{slug}").get_json()["data"]
    assert SECRET not in str(body)
    preview = next(l for l in body["modules"][0]["lessons"] if l["id"] == preview_id)
    if access == "external":  # an external course never exposes first-party bodies
        assert preview["contentAvailable"] is False and PREVIEW not in str(body)
    else:
        assert PREVIEW in str(preview["content"])
    # A non-preview Circle lesson's knowledge check stays closed to visitors.
    assert client.post(f"/api/v1/learning/lessons/{locked_id}/knowledge-check", json={"answers": {}}).status_code == 403


def test_product_course_preview_requires_explicit_flag(client, app, editor_token, instructor_slug):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningLesson, LearningProgram

    h = auth_headers(editor_token)
    pid, (preview_id, _locked) = _course(client, h, instructor_slug, preview=False)
    with app.app_context():  # a premium course (the Product wiring is covered by the commerce suites)
        program = db.session.get(LearningProgram, pid)
        program.access_type, program.status = "product", "published"
        db.session.commit()
        slug = program.slug
    body = client.get(f"/api/v1/learning/{slug}").get_json()["data"]
    assert PREVIEW not in str(body) and SECRET not in str(body)  # nothing until an editor opts in
    with app.app_context():
        db.session.get(LearningLesson, preview_id).is_preview = True
        db.session.commit()
    body = client.get(f"/api/v1/learning/{slug}").get_json()["data"]
    assert PREVIEW in str(body) and SECRET not in str(body)


def test_preview_flag_is_kept_when_omitted_and_editor_sees_it(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid, (preview_id, locked_id) = _course(client, h, instructor_slug)
    data = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]
    module = data["modules"][0]
    assert [l["is_preview"] for l in module["lessons"]] == [True, False]
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"id": module["id"], "title": "M1", "lessons": [
        {"id": preview_id, "title": "Preview lesson", "lessonType": "text", "content": module["lessons"][0]["content"]},
        {"id": locked_id, "title": "Locked lesson", "lessonType": "text", "isPreview": False, "content": module["lessons"][1]["content"]}]}]})
    assert [l["is_preview"] for l in res.get_json()["data"]["modules"][0]["lessons"]] == [True, False]


def test_migration_is_additive_and_keeps_existing_courses_public():
    import os

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations"))
    script = ScriptDirectory.from_config(config)
    assert script.get_heads() == ["c4a8e2d6f1b3"]
    revision = script.get_revision("c4a8e2d6f1b3")
    assert revision.down_revision == "b7e3f1a5c9d2"
    source = open(revision.path).read()
    # Existing rows get false (public) first; only then does the default flip.
    assert source.index("server_default=sa.false()") < source.index("server_default=sa.true()")
