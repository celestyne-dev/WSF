"""Platform hardening Batch B3: over-limit Studio content is refused with a
field-specific message instead of being silently cut off by the sanitiser."""
import re
from pathlib import Path

import pytest

from app.services.content_blocks import sanitize_content_blocks
from app.services.content_limits import BLOCK_LIMITS, QUESTION_LIMITS, block_problems
from tests.conftest import auth_headers
from tests.test_learning_cms import editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program
from tests.test_learning_expansion_phase6 import _put, _q, _quiz


def _lesson(content):
    return [{"title": "Module 1", "lessons": [{"title": "Lesson A", "lessonType": "text", "content": content}]}]


def test_every_limit_the_sanitiser_enforces_is_reported_first():
    over = [
        {"type": "reflection", "title": "R", "prompts": ["p"] * 6},
        {"type": "reflection", "title": "R", "prompts": ["x" * 301]},
        {"type": "checklist", "title": "C", "items": ["i"] * 21},
        {"type": "keyTakeaways", "title": "K", "items": ["t"] * 13},
        {"type": "caseStudy", "title": "C" * 161, "text": "", "questions": ["q"] * 6},
        {"type": "furtherReading", "title": "F", "links": [{"label": "L", "url": "https://example.org"}] * 9},
        {"type": "knowledgeCheck", "title": "K", "questions": [_q(f"q{i}") for i in range(6)]},
        {"type": "video", "title": "V", "url": "https://youtu.be/x", "transcript": "w" * 50001},
        {"type": "assignment", "title": "A", "kind": "long", "scenario": "s" * 3001, "minWords": 600, "maxWords": 500},
        {"type": "quiz", "title": "Q", "passingScore": 150, "questions": [_q(f"q{i}") for i in range(26)]},
    ]
    problems = block_problems(over)
    joined = "\n".join(problems)
    for expected in ["Block 1 (Reflection): 6 prompts; the limit is 5.", "Block 2 (Reflection), prompt 1: 301 characters; the limit is 300.",
                     "Block 3 (Checklist): 21 items; the limit is 20.", "Block 4 (Key takeaways): 13 items; the limit is 12.",
                     "Block 5 (Case study): the title is 161 characters; the limit is 160.", "Block 5 (Case study): 6 questions; the limit is 5.",
                     "Block 6 (Further reading): 9 links; the limit is 8.", "Block 7 (Knowledge check): 6 questions; the limit is 5.",
                     "Block 8 (Video): the transcript is 50,001 characters; the limit is 50,000.",
                     "Block 9 (Assignment): the scenario is 3,001 characters; the limit is 3,000.",
                     "Block 9 (Assignment): the minimum words (600) is more than the maximum (500).",
                     "Block 10 (Quiz): 26 questions; the limit is 25.", "Block 10 (Quiz): the passing score must be a whole number from 1 to 100."]:
        assert expected in joined, expected
    # Content exactly at every limit passes and survives the sanitiser unchanged in length.
    at_limit = [{"type": "reflection", "title": "R" * 80, "prompts": ["x" * 300] * 5},
                {"type": "checklist", "title": "C", "items": ["i" * 200] * 20},
                {"type": "knowledgeCheck", "title": "K", "questions": [{**_q(f"q{i}"), "prompt": "p" * 300, "explanation": "e" * 600,
                                                                        "scenario": "s" * 1500} for i in range(5)]}]
    assert block_problems(at_limit) == []
    clean = sanitize_content_blocks(at_limit)
    assert len(clean[0]["prompts"]) == 5 and all(len(p) == 300 for p in clean[0]["prompts"]) and len(clean[1]["items"]) == 20
    assert len(clean[2]["questions"]) == 5 and len(clean[2]["questions"][0]["scenario"]) == 1500
    # Entities count as one character, as the sanitiser counts them.
    assert block_problems([{"type": "checklist", "title": "&amp;" * 80, "items": []}]) == []


def test_lesson_save_refuses_over_limit_content_and_keeps_what_was_stored(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _ = _make_program(app, lesson_count=0, registration_required=True)
    ok = _put(client, h, pid, _lesson([{"type": "reflection", "title": "R", "prompts": ["one", "two"]}]))
    assert ok.status_code == 200, ok.get_json()
    bad = _put(client, h, pid, _lesson([{"type": "reflection", "title": "R", "prompts": [f"p{i}" for i in range(7)]}]))
    assert bad.status_code == 422
    err = bad.get_json()["error"]
    assert 'Module 1, lesson "Lesson A"' in err["message"] and "nothing was cut off" in err["message"]
    assert "Block 1 (Reflection): 7 prompts; the limit is 5." in err["details"]["limits"]
    stored = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]
    assert stored["modules"][0]["lessons"][0]["content"][0]["prompts"] == ["one", "two"]  # untouched
    # Option text, module assessments and the final assessment are checked too.
    long_option = _quiz(questions=[{**_q("q1"), "options": [{"id": "a", "text": "A" * 201, "correct": True}, {"id": "b", "text": "B"}]}])
    assert _put(client, h, pid, _lesson([long_option])).status_code == 422
    module = {**_lesson([])[0], "assessment": {"title": "M", "questions": [_q(f"q{i}") for i in range(26)]}}
    res = _put(client, h, pid, [module])
    assert res.status_code == 422 and 'Module "Module 1" assessment: 26 questions; the limit is 25.' in res.get_json()["error"]["details"]["limits"]


def test_frontend_mirror_matches_backend_limits():
    js = Path(__file__).resolve().parents[2] / "frontend" / "src" / "constants" / "contentLimits.js"
    if not js.exists():
        pytest.skip("frontend not present")
    text = js.read_text()
    for kind, spec in BLOCK_LIMITS.items():
        for field, limit in spec.get("fields", {}).items():
            assert re.search(rf"{kind}:\s*\{{[^}}]*fields:\s*\{{[^}}]*\b{field}:\s*{limit}\b", text, re.S), f"{kind}.{field}"
    for key, value in QUESTION_LIMITS.items():
        assert re.search(rf"\b{key}:\s*{value}\b", text), key


def test_every_studio_block_editor_save_path_checks_limits_and_unsafe_links(client, app, editor_token):  # noqa: F811
    """Batch B checkpoint: the remaining description/content save paths
    (newsletter, organisations, products, jobs, opportunities, Circle plans,
    mentorship, Community, Advertise) use the editor path too, so nothing
    over a limit is silently cut and an unsafe link is refused, not dropped."""
    import pathlib
    import re

    api = pathlib.Path(app.root_path) / "api" / "v1"
    offenders = [f.name for f in api.glob("*.py") if re.search(r"(=|return|\()\s*sanitize_content_blocks\(", f.read_text())]
    assert offenders == [], offenders
