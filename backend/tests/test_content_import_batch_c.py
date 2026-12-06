"""Hardening Batch C6: Markdown and course-JSON import/export."""
import copy
import json
import pathlib

import pytest

from app.extensions import db
from tests.conftest import auth_headers
from tests.test_guest_checkout import protected_root  # noqa: F401
from tests.test_learning_cms import editor_token  # noqa: F401

SAMPLES = pathlib.Path(__file__).resolve().parents[2] / "docs" / "studio-import-samples"


def _sample(name):
    text = (SAMPLES / name).read_text()
    return json.loads(text) if name.endswith(".json") else text


def _md(client, h, markdown, target):
    return client.post("/api/v1/studio/markdown/import", headers=h, json={"markdown": markdown, "target": target})


# --- Markdown -----------------------------------------------------------------

def test_markdown_import_converts_reports_and_never_passes_html(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    md = ("# Title\n\nHi **there** <script>alert(1)</script> [x](javascript:alert(1)) [ok](https://example.org/a_(b))\n\n"
          "| a | b |\n|---|---|\n\n![pic](/p.png)\n\n- a\n  - nested\n\n###### deep\n\n:::keyTakeaways K\n- one\n:::\n")
    res = _md(client, h, md, "page")
    assert res.status_code == 200, res.get_json()
    data = res.get_json()["data"]
    assert data["title"] == "Title"
    text = json.dumps(data["blocks"])
    assert "<script" not in text and "javascript:" not in text
    assert 'href=\\"https://example.org/a_(b)\\"' in text
    elements = {(u["element"], u["action"]) for u in data["unsupported"]}
    assert {("HTML tag", "converted"), ("Link", "converted"), ("Table", "not imported"), ("Image", "not imported"),
            ("Nested list", "converted"), ("Key takeaways block", "converted")} <= elements
    assert all(u["line"] >= 1 for u in data["unsupported"])
    assert [b["type"] for b in data["blocks"]] == ["paragraph", "list", "heading", "highlight"]
    assert data["blocks"][2]["level"] == 4
    assert data["stats"]["blocks"] == 4 and data["stats"]["words"] > 0
    # The same container is a real block in a lesson.
    lesson = _md(client, h, md, "lesson").get_json()["data"]
    assert lesson["blocks"][-1]["type"] == "keyTakeaways"


def test_markdown_import_checks_limits_first_and_reports_studio_limits(client, app, editor_token):  # noqa: F811
    from app.services.content_markdown import MAX_MARKDOWN_CHARS

    h = auth_headers(editor_token)
    too_big = _md(client, h, "a" * (MAX_MARKDOWN_CHARS + 1), "page").get_json()["data"]
    assert not too_big["ok"] and "import limit" in too_big["errors"][0] and too_big["blocks"] == []
    many = ":::reflection R\n" + "".join(f"- prompt {i}\n" for i in range(7)) + ":::\n"
    over = _md(client, h, many, "lesson").get_json()["data"]
    assert not over["ok"] and any("7 prompts; the limit is 5" in p for p in over["problems"])
    assert len(over["blocks"][0]["prompts"]) == 5  # preview shows what saving would keep; the save refuses (422)
    empty = _md(client, h, "   ", "page").get_json()["data"]
    assert not empty["ok"] and empty["errors"]


def test_markdown_permissions_follow_the_editor(client, app):
    from tests.test_guest_checkout import _member

    learner, _ = _member(client, "md-learner@example.invalid")
    assert client.post("/api/v1/studio/markdown/import", json={"markdown": "x", "target": "page"}).status_code == 401
    assert client.post("/api/v1/studio/markdown/import", headers=learner,
                       json={"markdown": "x", "target": "lesson"}).status_code == 403
    assert client.post("/api/v1/studio/markdown/export", headers=learner,
                       json={"blocks": [], "target": "page"}).status_code == 403


@pytest.mark.parametrize("name,target", [("1-legal-policy-structure.md", "page"), ("2-long-article.md", "article"),
                                         ("5-mixed-media-lesson.md", "lesson")])
def test_markdown_samples_import_and_round_trip(client, app, editor_token, name, target):  # noqa: F811
    h = auth_headers(editor_token)
    data = _md(client, h, _sample(name), target).get_json()["data"]
    assert data["ok"], (data["errors"], data["problems"])
    assert data["unsupported"] == []
    exported = client.post("/api/v1/studio/markdown/export", headers=h,
                           json={"blocks": data["blocks"], "target": target, "includeAnswers": True}).get_json()["data"]
    again = _md(client, h, exported["markdown"], target).get_json()["data"]

    def strip(blocks):
        return [{k: v for k, v in b.items() if k != "id"} for b in blocks]

    assert strip(again["blocks"]) == strip(data["blocks"])


def test_markdown_export_hides_answers_unless_asked(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    blocks = _md(client, h, _sample("5-mixed-media-lesson.md"), "lesson").get_json()["data"]["blocks"]
    plain = client.post("/api/v1/studio/markdown/export", headers=h, json={"blocks": blocks, "target": "lesson"})
    text = plain.get_json()["data"]["markdown"]
    assert '"correct"' not in text and '"explanation"' not in text
    assert any("without correct answers" in n for n in plain.get_json()["data"]["notes"])
    # Answers are only for lessons (a page has none) and only when asked.
    page = client.post("/api/v1/studio/markdown/export", headers=h,
                       json={"blocks": blocks, "target": "page", "includeAnswers": True}).get_json()["data"]["markdown"]
    assert '"correct"' not in page


# --- Course JSON ----------------------------------------------------------------

def _validate(client, h, document):
    return client.post("/api/v1/learning/admin/programs/import/validate", headers=h, json={"document": document})


def _import(client, h, document):
    return client.post("/api/v1/learning/admin/programs/import", headers=h, json={"document": document})


@pytest.mark.parametrize("name", ["3-complete-program.json", "4-multi-lesson-module.json", "6-module-assessment.json",
                                  "7-final-assessment.json"])
def test_json_samples_validate_without_writing(client, app, editor_token, name):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    before = LearningProgram.query.count()
    res = _validate(client, h, _sample(name))
    assert res.status_code == 200, res.get_json()
    data = res.get_json()["data"]
    assert data["valid"], data["errors"]
    assert LearningProgram.query.count() == before  # the dry run rolled back


def test_complete_program_import_creates_a_draft_with_everything(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    doc = _sample("3-complete-program.json")
    summary = _validate(client, h, doc).get_json()["data"]["summary"]
    assert summary["modules"] == 2 and summary["lessons"] == 6
    assert summary["moduleAssessments"] == 1 and summary["finalAssessmentQuestions"] == 3
    assert summary["quizzes"] == 1 and summary["assignments"] == 1 and summary["minutes"] == 70
    res = _import(client, h, doc)
    assert res.status_code == 201, res.get_json()
    pid = res.get_json()["data"]["program"]["id"]
    db.session.expire_all()
    program = db.session.get(LearningProgram, pid)
    assert program.status == "draft" and program.access_type == "free" and program.product_id is None
    assert [m.title for m in sorted(program.modules, key=lambda m: m.sort_order)] == ["Leading through change",
                                                                                     "Feedback and one-to-ones"]
    first = sorted(program.modules, key=lambda m: m.sort_order)[0]
    assert len(first.assessment["questions"]) == 2
    assert first.lessons[1].content[-1]["type"] == "checklist"  # the "markdown" lesson was converted
    assert len(program.final_assessment) == 3 and program.final_assessment_required is True
    assert program.overview[0]["type"] == "heading"
    from app.models.audit import AuditLog

    assert AuditLog.query.filter_by(action="learning.import", entity_id=str(pid)).count() == 1


def test_import_errors_name_the_exact_place_and_create_nothing(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    doc = copy.deepcopy(_sample("3-complete-program.json"))
    lesson = doc["modules"][1]["lessons"][0]
    lesson["content"][-1]["questions"][0]["options"][0]["correct"] = False  # quiz with no right answer
    lesson["content"].append({"type": "video", "url": "https://evil.example/v"})
    doc["modules"][0]["lessons"][0]["colour"] = "red"
    doc["modules"][0]["assessment"]["questions"][0]["options"] = [{"text": "only one", "correct": True}]
    before = LearningProgram.query.count()
    data = _validate(client, h, doc).get_json()["data"]
    assert not data["valid"]
    paths = {(e["path"], e.get("field")) for e in data["errors"]}
    quiz = 'Module 2 "Feedback and one-to-ones" › Lesson 1 "A structure for feedback" › Block 2 (Quiz)'
    assert (quiz, "questions") in paths
    assert ('Module 2 "Feedback and one-to-ones" › Lesson 1 "A structure for feedback" › Block 3 (Video)', "url") in paths
    assert ('Module 1 "Leading through change" › Lesson 1 "Start with the why"', "colour") in paths
    assert any(e["path"] == 'Module 1 "Leading through change" › Assessment' and "two answer options" in e["message"]
               for e in data["errors"])
    res = _import(client, h, doc)
    assert res.status_code == 422 and res.get_json()["error"]["details"]["errorCount"] == data["errorCount"]
    assert LearningProgram.query.count() == before
    bad = client.post("/api/v1/learning/admin/programs/import/validate", headers=h, json={"document": "{ not json"})
    assert bad.status_code == 422 and "line 1" in bad.get_json()["error"]["message"]
    wrong = _validate(client, h, {"format": "wsf-program", "version": 2, "program": {"title": "x"}}).get_json()["data"]
    assert wrong["errors"][0]["field"] == "version"


def test_import_never_touches_commerce_access_status_or_other_records(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram
    from app.models.user import Role, User

    h = auth_headers(editor_token)
    doc = copy.deepcopy(_sample("6-module-assessment.json"))
    doc["program"].update({"status": "published", "accessType": "circle_only", "productSlug": "anything", "price": 10,
                           "featured": True, "slug": "chosen", "certificateEnabled": True, "id": 1})
    doc["modules"][0]["lessons"][0].update({"isPreview": True, "id": 999999})
    doc["modules"][0]["id"] = 999999
    users, roles = User.query.count(), Role.query.count()
    data = _validate(client, h, doc).get_json()["data"]
    assert data["valid"], data["errors"]
    ignored = {i["field"] for i in data["summary"]["ignoredFields"]}
    assert {"status", "accessType", "productSlug", "price", "featured", "slug", "certificateEnabled", "isPreview"} <= ignored
    pid = _import(client, h, doc).get_json()["data"]["program"]["id"]
    db.session.expire_all()
    p = db.session.get(LearningProgram, pid)
    assert (p.status, p.access_type, p.product_id, p.featured, p.slug != "chosen") == ("draft", "free", None, False, True)
    assert p.certificate_enabled in (None, False, True) and p.id != 1
    assert not any(lesson.is_preview for m in p.modules for lesson in m.lessons)
    assert all(m.id != 999999 for m in p.modules)
    assert (User.query.count(), Role.query.count()) == (users, roles)


def test_files_become_placeholders_that_block_publishing(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    md = _sample("5-mixed-media-lesson.md")
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "Placeholder course"},
           "modules": [{"title": "M", "lessons": [
               {"title": "Feedback", "markdown": md},
               {"title": "Upload", "content": [{"type": "audio", "source": "upload", "materialId": 1, "title": "Talk"}]}]}]}
    data = _validate(client, h, doc).get_json()["data"]
    assert data["valid"], data["errors"]
    assert data["summary"]["placeholders"] == 2
    assert any("placeholder" in n["message"] for n in data["notices"])
    pid = _import(client, h, doc).get_json()["data"]["program"]["id"]
    db.session.expire_all()
    program = db.session.get(LearningProgram, pid)
    blocks = [b for m in program.modules for lesson in m.lessons for b in lesson.content]
    holders = [b for b in blocks if b.get("importPlaceholder")]
    assert len(holders) == 2 and not any(b["type"] in ("material",) for b in blocks)
    assert all(b["title"].startswith("File to add: ") for b in holders)
    assert not any(b.get("type") == "audio" and b.get("source") == "upload" for b in blocks)
    from app.api.v1.learning import _validate_for_publish
    from app.utils.responses import ApiError

    with pytest.raises(ApiError) as exc:
        _validate_for_publish(program)
    assert any("placeholder" in e for e in exc.value.errors)


def test_export_has_no_learner_data_answers_only_when_asked_and_round_trips(client, app, editor_token):  # noqa: F811
    from tests.test_learning_privacy_batch_c import _learner_world

    world = _learner_world(client, app, editor_token, "export-c6@example.invalid")
    h, pid = world["h"], world["pid"]
    plain = client.get(f"/api/v1/learning/admin/programs/{pid}/export", headers=h)
    assert plain.status_code == 200
    doc = plain.get_json()["data"]
    text = json.dumps(doc)
    for secret in ('"correct"', '"explanation"', "protected", "token", "export-c6@", "enrollment", "attempt",
                   "certificate", "price", "product"):
        assert secret not in text, secret
    assert doc["includesAnswers"] is False and doc["format"] == "wsf-program"
    full = client.get(f"/api/v1/learning/admin/programs/{pid}/export?answers=1", headers=h).get_json()["data"]
    assert '"correct"' in json.dumps(full)
    from app.models.audit import AuditLog

    assert AuditLog.query.filter_by(action="learning.export", entity_id=str(pid)).count() == 2
    from tests.test_guest_checkout import _member

    learner, _ = _member(client, "not-staff-c6@example.invalid")
    assert client.get(f"/api/v1/learning/admin/programs/{pid}/export", headers=learner).status_code == 403
    # Round trip into the SAME course: ids kept, files kept, no removals.
    same = client.post(f"/api/v1/learning/admin/programs/{pid}/import/validate", headers=h,
                       json={"document": full}).get_json()["data"]
    assert same["valid"], same["errors"]
    assert same["diff"]["modulesAdded"] == 0 and same["diff"]["lessonsAdded"] == 0
    assert same["diff"]["lessonsRemoved"] == [] and same["diff"]["modulesRemoved"] == []
    assert same["summary"]["placeholders"] == 0
    # ... and into a NEW course: a separate draft, files become placeholders.
    new = _validate(client, h, full).get_json()["data"]
    assert new["valid"], new["errors"]
    assert new["summary"]["placeholders"] == same["summary"]["placeholders"] + _files(full)


def _files(doc):
    return sum(1 for m in doc["modules"] for lesson in m["lessons"] for b in lesson.get("content", [])
               if b.get("type") == "material" or (b.get("type") == "audio" and b.get("source") == "upload"))


def test_existing_course_import_reports_diff_and_writes_nothing(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    pid = _import(client, h, _sample("4-multi-lesson-module.json")).get_json()["data"]["program"]["id"]
    exported = client.get(f"/api/v1/learning/admin/programs/{pid}/export?answers=1", headers=h).get_json()["data"]
    module = exported["modules"][0]
    module["lessons"].pop(0)  # remove one
    module["lessons"].append({"title": "Brand new", "content": [{"type": "paragraph", "text": "New"}]})
    exported["modules"].append({"id": 123456, "title": "Not yours"})
    db.session.expire_all()
    before = [(lesson.id, lesson.title) for m in db.session.get(LearningProgram, pid).modules for lesson in m.lessons]
    data = client.post(f"/api/v1/learning/admin/programs/{pid}/import/validate", headers=h,
                       json={"document": exported}).get_json()["data"]
    assert data["valid"], data["errors"]
    diff = data["diff"]
    assert diff["modulesUpdated"] == 1 and diff["modulesAdded"] == 1 and diff["lessonsAdded"] == 1
    assert [r["title"] for r in diff["lessonsRemoved"]] == ["A structure for feedback"]
    assert any("not a module of this course" in n["message"] for n in data["notices"])
    assert "id" not in data["modules"][1]  # the foreign id was dropped, never reattached
    db.session.expire_all()
    after = [(lesson.id, lesson.title) for m in db.session.get(LearningProgram, pid).modules for lesson in m.lessons]
    assert after == before
    # The editor then saves through the normal curriculum PUT (ids kept).
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": data["modules"]})
    assert res.status_code == 200, res.get_json()
    kept = {lesson["id"] for m in res.get_json()["data"]["modules"] for lesson in m["lessons"]}
    assert {lid for lid, _ in before[1:]} <= kept


# --- C7: duplicate a whole course ----------------------------------------------

def test_duplicate_course_copies_content_never_learners_or_commerce(client, app, editor_token, protected_root):  # noqa: F811
    from app.models.learning import LearningProgram
    from app.models.learning_certificate import LearningCertificate
    from app.models.learning_enrollment import LearningAssessmentAttempt, LearningEnrollment, LearningLessonProgress
    from tests.test_learning_privacy_batch_c import _learner_world

    world = _learner_world(client, app, editor_token, "dup-c7@example.invalid")
    h, pid = world["h"], world["pid"]
    source = db.session.get(LearningProgram, pid)
    source.access_type = "free"
    db.session.commit()
    counts = (LearningEnrollment.query.count(), LearningLessonProgress.query.count(),
              LearningAssessmentAttempt.query.count(), LearningCertificate.query.count())
    res = client.post(f"/api/v1/learning/admin/programs/{pid}/duplicate", headers=h)
    assert res.status_code == 201, res.get_json()
    new_id = res.get_json()["data"]["program"]["id"]
    db.session.expire_all()
    src, copy = db.session.get(LearningProgram, pid), db.session.get(LearningProgram, new_id)
    assert copy.title == f"{src.title} (copy)" and copy.slug != src.slug
    assert copy.status == "draft" and copy.product_id is None and copy.featured is False
    assert copy.primary_instructor_id == src.primary_instructor_id
    src_lessons = [lesson for m in src.modules for lesson in m.lessons]
    new_lessons = [lesson for m in copy.modules for lesson in m.lessons]
    assert [x.title for x in new_lessons] == [x.title for x in src_lessons]
    assert not {x.id for x in new_lessons} & {x.id for x in src_lessons}
    assert not any(x.is_preview for x in new_lessons)
    # Quiz questions keep their answers (it is the same course content) ...
    src_quiz = next(b for x in src_lessons for b in x.content if b["type"] == "quiz")
    new_quiz = next(b for x in new_lessons for b in x.content if b["type"] == "quiz")
    assert [o["correct"] for q in new_quiz["questions"] for o in q["options"]] == \
        [o["correct"] for q in src_quiz["questions"] for o in q["options"]]
    # ... but no learner record of any kind is copied, and files are placeholders.
    assert counts == (LearningEnrollment.query.count(), LearningLessonProgress.query.count(),
                      LearningAssessmentAttempt.query.count(), LearningCertificate.query.count())
    assert LearningEnrollment.query.filter_by(learning_program_id=new_id).count() == 0
    blocks = [b for x in new_lessons for b in x.content]
    assert not any(b["type"] == "material" for b in blocks)
    assert any(b.get("importPlaceholder") for b in blocks)
    from app.models.audit import AuditLog

    assert AuditLog.query.filter_by(action="learning.duplicate", entity_id=str(new_id)).count() == 1
    from tests.test_guest_checkout import _member

    learner, _ = _member(client, "dup-not-staff@example.invalid")
    assert client.post(f"/api/v1/learning/admin/programs/{pid}/duplicate", headers=learner).status_code == 403


# --- C8: further import cases ---------------------------------------------------

def _media(app):
    from app.models.media import Media

    m = Media(original_filename="c8.png", stored_filename="c8.png", file_path="/tmp/c8.png", public_url="/uploads/c8.png",
              mime_type="image/png")
    db.session.add(m)
    db.session.commit()
    return m.id


def test_media_references_are_kept_on_export_and_checked_on_import(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    mid = _media(app)
    image = {"type": "image", "media": {"id": mid, "mediaPath": "/uploads/c8.png"}, "alt": "A chart", "caption": ""}
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "Media course"},
           "modules": [{"title": "M", "lessons": [{"title": "L", "content": [image]}]}]}
    pid = _import(client, h, doc).get_json()["data"]["program"]["id"]
    exported = client.get(f"/api/v1/learning/admin/programs/{pid}/export", headers=h).get_json()["data"]
    assert exported["modules"][0]["lessons"][0]["content"][0]["media"]["id"] == mid
    missing = copy.deepcopy(doc)
    missing["modules"][0]["lessons"][0]["content"][0]["media"] = {"id": 987654, "mediaPath": "/uploads/x.png"}
    data = _validate(client, h, missing).get_json()["data"]
    assert not data["valid"]
    assert any(e["field"] == "media" and "Block 1 (Image)" in e["path"] and "Media Library" in e["message"] for e in data["errors"])
    md = '```wsf-block\n{"type": "image", "media": {"id": 987654}, "alt": "x"}\n```\n'
    res = _md(client, h, md, "page").get_json()["data"]
    assert not res["ok"] and any("Media Library" in p for p in res["problems"])


def test_duplicate_titles_get_unique_slugs(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    doc = _sample("6-module-assessment.json")
    ids = [_import(client, h, doc).get_json()["data"]["program"]["id"] for _ in range(3)]
    db.session.expire_all()
    slugs = [db.session.get(LearningProgram, i).slug for i in ids]
    assert len(set(slugs)) == 3


def test_large_course_import_72_lessons(client, app, editor_token):  # noqa: F811
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    modules = [{"title": f"Module {m + 1}", "lessons": [
        {"title": f"Lesson {m * 8 + i + 1}", "durationMinutes": 10,
         "markdown": f"## Part {i + 1}\n\nText for lesson {m * 8 + i + 1}.\n\n:::keyTakeaways Points\n- One\n- Two\n:::\n"}
        for i in range(8)]} for m in range(9)]
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "Seventy-two"}, "modules": modules}
    data = _validate(client, h, doc).get_json()["data"]
    assert data["valid"], data["errors"][:3]
    assert data["summary"]["lessons"] == 72 and data["summary"]["minutes"] == 720
    pid = _import(client, h, doc).get_json()["data"]["program"]["id"]
    db.session.expire_all()
    program = db.session.get(LearningProgram, pid)
    titles = [lesson.title for m in sorted(program.modules, key=lambda x: x.sort_order)
              for lesson in sorted(m.lessons, key=lambda x: x.sort_order)]
    assert titles == [f"Lesson {n}" for n in range(1, 73)]


def test_import_limits_are_checked_before_converting(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    too_many = {"format": "wsf-program", "version": 1, "program": {"title": "x"},
                "modules": [{"title": f"M{i}", "lessons": []} for i in range(61)]}
    data = _validate(client, h, too_many).get_json()["data"]
    assert not data["valid"] and "import limit is 60" in data["errors"][0]["message"]
    over = copy.deepcopy(_sample("6-module-assessment.json"))
    over["modules"][0]["lessons"][0]["content"] = [{"type": "reflection", "title": "R", "prompts": ["p"] * 7}]
    data = _validate(client, h, over).get_json()["data"]
    assert any("7 prompts; the limit is 5" in e["message"] for e in data["errors"])
    missing = {"format": "wsf-program", "version": 1, "program": {}, "modules": [{"lessons": [{}]}]}
    fields = {(e["path"], e.get("field")) for e in _validate(client, h, missing).get_json()["data"]["errors"]}
    assert ("Course", "title") in fields and ("Module 1", "title") in fields and ("Module 1 › Lesson 1", "title") in fields
