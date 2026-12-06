"""Hardening Batch C (final checkpoint): every example and rule documented in
STUDIO_CONTENT_IMPORT_GUIDE.md is checked against the implemented importer,
so the guide can never describe something the Studio does not do."""
import json
import pathlib
import re

import pytest

from tests.conftest import auth_headers
from tests.test_learning_cms import editor_token  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUIDE = (ROOT / "STUDIO_CONTENT_IMPORT_GUIDE.md").read_text()


def _fences(lang):
    return re.findall(rf"```{lang}\n(.*?)\n```", GUIDE, re.S)


def _md(client, h, text, target="lesson"):
    res = client.post("/api/v1/studio/markdown/import", headers=h, json={"markdown": text, "target": target})
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _validate(client, h, doc):
    return client.post("/api/v1/learning/admin/programs/import/validate", headers=h, json={"document": doc}).get_json()["data"]


def test_schema_reference_names_only_accepted_fields():
    from app.services.program_import import FINAL_ASSESSMENT_FIELDS, LESSON_FIELDS, MODULE_FIELDS, PROGRAM_FIELDS

    skeleton = json.loads(_fences("json")[0])
    assert skeleton["format"] == "wsf-program" and skeleton["version"] == 1
    assert set(skeleton["program"]) <= PROGRAM_FIELDS
    assert set(skeleton["program"]["finalAssessment"]) <= FINAL_ASSESSMENT_FIELDS
    module = skeleton["modules"][0]
    assert set(module) <= MODULE_FIELDS
    assert set(module["lessons"][0]) <= LESSON_FIELDS


def test_documented_limits_match_the_code():
    from app.api.v1.learning import MAX_AUDIO_BLOCKS_PER_LESSON, MAX_VIDEO_BLOCKS_PER_LESSON
    from app.services.content_limits import BLOCK_LIMITS, QUESTION_LIMITS
    from app.services.content_markdown import MAX_IMPORT_BLOCKS, MAX_MARKDOWN_CHARS
    from app.services.learning_assignments import MAX_ASSIGNMENTS_PER_LESSON
    from app.services.program_import import MAX_BLOCKS_PER_LESSON, MAX_JSON_BYTES, MAX_LESSONS, MAX_MODULES

    assert (MAX_MARKDOWN_CHARS, MAX_IMPORT_BLOCKS) == (200_000, 400)
    assert (MAX_JSON_BYTES, MAX_MODULES, MAX_LESSONS, MAX_BLOCKS_PER_LESSON) == (2_000_000, 60, 400, 200)
    assert "200,000 characters, 400 blocks" in GUIDE and "2 MB, 60 modules, 400 lessons, 200 blocks per lesson" in GUIDE
    assert (MAX_VIDEO_BLOCKS_PER_LESSON, MAX_AUDIO_BLOCKS_PER_LESSON, MAX_ASSIGNMENTS_PER_LESSON) == (12, 12, 3)
    assert BLOCK_LIMITS["quiz"]["questions"] == 25 and BLOCK_LIMITS["knowledgeCheck"]["questions"] == 5
    assert BLOCK_LIMITS["reflection"]["lists"]["prompts"][0] == 5
    assert (QUESTION_LIMITS["options"], QUESTION_LIMITS["prompt"], QUESTION_LIMITS["option"], QUESTION_LIMITS["explanation"]) == (6, 300, 200, 600)


def test_every_documented_markdown_construct_converts_as_described(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    cases = [
        ("# Title\n\n## Two\n\n### Three\n\n#### Four\n\n##### Five", ["heading"] * 4),
        ("Text with **bold**, *italic*, [a link](https://example.org) and <https://example.org>.", ["paragraph"]),
        ("- one\n- two", ["list"]),
        ("3. three\n4. four", ["list"]),
        ("- [ ] first\n- [ ] second", ["checklist"]),
        ("> A quote\n> — Someone", ["blockquote"]),
        ("> [!NOTE] Title\n> Body text", ["highlight"]),
        ("Before\n\n---\n\nAfter", ["paragraph", "divider", "paragraph"]),
        (":::callout Title\nText\n:::", ["highlight"]),
        (":::pullquote Name\nWords\n:::", ["pullquote"]),
        (":::keyTakeaways Title\n- a\n- b\n:::", ["keyTakeaways"]),
        (":::checklist Title\n- a\n:::", ["checklist"]),
        (":::reflection Title\n- a question?\n:::", ["reflection"]),
        (":::tryThis Title\nDo this.\n:::", ["tryThis"]),
        (":::summary Title\nIn short.\n:::", ["summary"]),
        (":::caseStudy Title\nA story.\n\n- What next?\n:::", ["caseStudy"]),
        (":::video Title\nhttps://www.youtube.com/watch?v=dQw4w9WgXcQ\nNotes.\n:::", ["video"]),
    ]
    for text, types in cases:
        data = _md(client, h, text)
        assert data["ok"], (text, data["errors"], data["problems"])
        assert [b["type"] for b in data["blocks"]] == types, (text, data["blocks"])
    first = _md(client, h, "# Title\n\nBody")
    assert first["title"] == "Title" and [b["type"] for b in first["blocks"]] == ["paragraph"]
    h5 = _md(client, h, "##### Five")
    assert h5["blocks"][0]["level"] == 4 and any("H5 heading became H4" in n for n in h5["notices"])
    numbered = _md(client, h, "3. three\n4. four")["blocks"][0]
    assert numbered["style"] == "number" and numbered.get("startNumber") == 3
    # Outside a lesson a lesson-only block becomes a Callout (reported).
    page = _md(client, h, ":::reflection Title\n- a?\n:::", target="page")
    assert [b["type"] for b in page["blocks"]] == ["highlight"] and page["unsupported"]


def test_documented_unsupported_elements_are_reported_with_lines(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    text = ("---\ntitle: x\n---\n\nIntro\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![alt](https://example.org/i.png)\n\n"
            "<div>kept text</div>\n\n```\ncode\n```\n\n[bad](javascript:alert(1))\n\n- a\n  - nested\n")
    data = _md(client, h, text)
    elements = " ".join(u["element"].lower() for u in data["unsupported"])
    for word in ("front matter", "table", "image", "html", "code", "link", "nested"):
        assert word in elements, (word, data["unsupported"])
    assert all(isinstance(u["line"], int) and u["line"] > 0 for u in data["unsupported"])
    assert "javascript" not in json.dumps(data["blocks"]) and "<div" not in json.dumps(data["blocks"])


def test_question_example_and_prompt_blocks_validate(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    question = {"prompt": "Which is right?", "kind": "single", "explanation": "Because.", "points": 2,
                "scenario": "A short situation.",
                "options": [{"text": "This", "correct": True}, {"text": "That", "correct": False}]}
    tf = {"prompt": "True?", "kind": "true_false", "options": [{"text": "True", "correct": True}, {"text": "False", "correct": False}]}
    prompt = _fences("text")[0]
    kc = json.loads(re.search(r'(\{"type":"knowledgeCheck".*?"explanation":"\.\.\."\}\]\})', prompt.replace("\n   ", "")).group(1))
    assignment = json.loads(re.search(r'(\{"type":"assignment".*?\})\n', prompt).group(1))
    kc["questions"][0].update(prompt="Pick", options=[{"text": "A", "correct": True}, {"text": "B", "correct": False}])
    assignment.update(title="Plan", instructions="Write a plan.")
    lesson_md = "## Lesson\n\nText.\n\n```wsf-block\n" + json.dumps([kc, assignment]) + "\n```\n"
    doc = {"format": "wsf-program", "version": 1,
           "program": {"title": "Guide check", "difficultyLevel": "beginner", "durationValue": 2, "durationUnit": "hours",
                       "learningOutcomes": ["One"], "overviewMarkdown": "## About\n\nText.",
                       "finalAssessment": {"settings": {"title": "Final", "instructions": "All.", "maxAttempts": 3},
                                           "required": True, "passingScore": 70, "questions": [question, tf]}},
           "modules": [{"title": "M1", "description": "",
                        "assessment": {"title": "Check", "passingScore": 70, "maxAttempts": 3, "questions": [question]},
                        "lessons": [{"title": "L1", "lessonType": "text", "summary": "", "durationMinutes": 10,
                                     "markdown": lesson_md},
                                    {"title": "L2", "lessonType": "text", "content": [
                                        {"type": "material", "label": "Workbook.pdf", "note": "The workbook"}]}]}]}
    data = _validate(client, h, doc)
    assert data["valid"], data["errors"]
    s = data["summary"]
    assert (s["knowledgeChecks"], s["assignments"], s["moduleAssessments"], s["finalAssessmentQuestions"], s["placeholders"]) == (1, 1, 1, 2, 1)


def test_documented_ignored_fields_are_reported_not_imported(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    program = {"title": "Ignored", "status": "published", "slug": "x", "accessType": "product", "checkoutMode": "guest",
               "productSlug": "p", "price": 100, "registrationRequired": False, "lifetimeAccess": "included",
               "circleInclusion": "included", "featured": True, "seo": {}, "heroMediaId": 1,
               "primaryInstructorSlug": "a", "providerOrganizationSlug": "o", "eventSlugs": [], "relatedArticleSlugs": [],
               "certificateEnabled": True, "completionRules": {}}
    doc = {"format": "wsf-program", "version": 1, "program": program,
           "modules": [{"title": "M", "lessons": [{"title": "L", "isPreview": True, "thumbnailMediaId": 1}]}]}
    data = _validate(client, h, doc)
    assert data["valid"], data["errors"]
    ignored = {f["field"] for f in data["summary"]["ignoredFields"]}
    assert set(program) - {"title"} <= ignored and {"isPreview", "thumbnailMediaId"} <= ignored


@pytest.mark.parametrize("where", ["program", "module", "lesson", "finalAssessment", "moduleAssessment"])
def test_unknown_fields_are_errors_that_name_their_place(client, app, editor_token, where):  # noqa: F811
    h = auth_headers(editor_token)
    q = {"prompt": "P", "kind": "single", "options": [{"text": "A", "correct": True}, {"text": "B", "correct": False}]}
    doc = {"format": "wsf-program", "version": 1,
           "program": {"title": "T", "finalAssessment": {"questions": [q]}},
           "modules": [{"title": "M", "assessment": {"title": "A", "questions": [q]}, "lessons": [{"title": "L"}]}]}
    target = {"program": doc["program"], "module": doc["modules"][0], "lesson": doc["modules"][0]["lessons"][0],
              "finalAssessment": doc["program"]["finalAssessment"], "moduleAssessment": doc["modules"][0]["assessment"]}[where]
    target["titel"] = "typo"
    data = _validate(client, h, doc)
    assert not data["valid"] and any(e.get("field") == "titel" for e in data["errors"]), data["errors"]


def test_error_example_names_the_exact_place(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "T"},
           "modules": [{"title": "Intro", "lessons": [{"title": "One"}]},
                       {"title": "Feedback", "lessons": [{"title": "A structure for feedback", "content": [
                           {"type": "paragraph", "text": "a"}, {"type": "paragraph", "text": "b"},
                           {"type": "video", "title": "V", "url": "https://example.org/v.mp4"}]}]}]}
    errors = _validate(client, h, doc)["errors"]
    assert any(e["path"] == 'Module 2 "Feedback" › Lesson 1 "A structure for feedback" › Block 3 (Video)' for e in errors), errors
    bad = client.post("/api/v1/learning/admin/programs/import/validate", headers=h, json={"document": '{"format": '})
    assert "line 1" in bad.get_json()["error"]["message"]


def test_misspelt_question_and_option_fields_are_errors(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    bad_q = {"prompt": "P", "kind": "single", "explaination": "typo",
             "options": [{"text": "A", "corect": True}, {"text": "B", "correct": False}]}
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "T"},
           "modules": [{"title": "M", "assessment": {"questions": [bad_q]},
                        "lessons": [{"title": "L", "content": [{"type": "quiz", "title": "Q", "questions": [bad_q]}]}]}]}
    fields = {(e["path"], e["field"]) for e in _validate(client, h, doc)["errors"]}
    assert any(f == "explaination" and "Assessment" in p and "Question 1" in p for p, f in fields), fields
    assert any(f == "corect" and "Assessment" in p for p, f in fields), fields
    assert any(f == "explaination" and "Block 1" in p for p, f in fields), fields
    # The same typo inside a Markdown wsf-block fence (lesson Markdown import).
    md = "```wsf-block\n" + json.dumps({"type": "knowledgeCheck", "title": "K", "questions": [bad_q]}) + "\n```\n"
    data = _md(client, h, md)
    assert not data["ok"] and "explaination" in json.dumps(data["problems"]) and "corect" in json.dumps(data["problems"]), data


def test_format_version_and_question_ranges_are_reported(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    wrong_format = _validate(client, h, {"format": "other", "version": 1, "program": {"title": "T"}, "modules": []})
    assert not wrong_format["valid"] and "wsf-program" in json.dumps(wrong_format["errors"])
    wrong_version = _validate(client, h, {"format": "wsf-program", "version": 2, "program": {"title": "T"}, "modules": []})
    assert not wrong_version["valid"]
    q = {"prompt": "P", "points": 50, "options": [{"text": "A", "correct": True}, {"text": "B"}]}
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "T"},
           "modules": [{"title": "M", "assessment": {"questions": [q]}, "lessons": []}]}
    data = _validate(client, h, doc)
    assert not data["valid"] and "points" in json.dumps(data["errors"]), data["errors"]
    # "assessment": null clears a module's assessment in an existing course.
    doc["modules"][0]["assessment"] = None
    ok = _validate(client, h, doc)
    assert ok["valid"], ok["errors"]
