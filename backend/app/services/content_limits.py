"""Platform hardening Batch B3: Studio content limits, checked BEFORE the
sanitiser runs.

content_blocks.py bounds every structured block (a reflection keeps at most
5 prompts of 300 characters, a quiz 25 questions, ...). The sanitiser stays
the last line of defence, but on its own it silently cut longer content.
At save time the editor now gets a 422 naming each block and field that is
over a limit, and nothing is stored, so nothing legitimate is ever cut off.

The same numbers are mirrored for the editors in
frontend/src/constants/contentLimits.js (a test keeps the two in step) and
documented in STUDIO_CONTENT_LIMITS.md.
"""
import html

from app.utils.responses import ApiError

QUESTION_LIMITS = {"prompt": 300, "option": 200, "explanation": 600, "scenario": 1500, "options": 6}
QUIZ_SETTING_RANGES = {"passingScore": (1, 100), "maxAttempts": (1, 50), "timeLimitMinutes": (1, 240)}
ASSIGNMENT_WORD_RANGES = {"minWords": (1, 5000), "maxWords": (1, 20000)}

# fields: plain-text characters; lists: (max items, max characters per item or None);
# questions: max questions; links: (max links, max label characters).
BLOCK_LIMITS = {
    "cta": {"fields": {"eyebrow": 80, "title": 160, "text": 600, "buttonLabel": 60}},
    "button": {"fields": {"label": 80}},
    "relatedBlock": {"fields": {"heading": 80}, "lists": {"articleSlugs": (3, None)}},
    "keyTakeaways": {"fields": {"title": 80}, "lists": {"items": (12, None)}},
    "tryThis": {"fields": {"title": 80}},
    "reflection": {"fields": {"title": 80}, "lists": {"prompts": (5, 300)}},
    "caseStudy": {"fields": {"title": 160}, "lists": {"questions": (5, 300)}},
    "checklist": {"fields": {"title": 80}, "lists": {"items": (20, 200)}},
    "knowledgeCheck": {"fields": {"title": 80}, "questions": 5},
    "resourceLink": {"fields": {"label": 120, "note": 300}},
    "furtherReading": {"fields": {"title": 80}, "links": (8, 160)},
    "summary": {"fields": {"title": 80}},
    "articleLink": {"fields": {"label": 160, "note": 300}},
    "video": {"fields": {"title": 160, "transcript": 50000}},
    "audio": {"fields": {"title": 160, "transcript": 50000}},
    "material": {"fields": {"label": 160, "note": 300}},
    "quiz": {"fields": {"title": 160}, "questions": 25},
    "assignment": {"fields": {"title": 160, "scenario": 3000}},
}

BLOCK_LABELS = {
    "cta": "Call to action", "button": "Button", "relatedBlock": "Related articles", "keyTakeaways": "Key takeaways",
    "tryThis": "Try this", "reflection": "Reflection", "caseStudy": "Case study", "checklist": "Checklist",
    "knowledgeCheck": "Knowledge check", "resourceLink": "Resource link", "furtherReading": "Further reading",
    "summary": "Summary", "articleLink": "Article link", "video": "Video", "audio": "Audio",
    "material": "Learning material", "quiz": "Quiz", "assignment": "Assignment",
}

_FIELD_NAMES = {"buttonLabel": "button label", "articleSlugs": "articles", "items": "items", "prompts": "prompts",
                "questions": "questions"}
_SINGULAR = {"items": "item", "prompts": "prompt", "questions": "question", "articleSlugs": "article"}


def plain_length(value):
    """Characters as the sanitiser counts them (tags removed, entities decoded)."""
    if not isinstance(value, str):
        return 0
    from app.services.content_blocks import _clean_plain_text

    return len(html.unescape(_clean_plain_text(value)))


def _non_blank(values):
    return [v for v in values if isinstance(v, str) and v.strip()] if isinstance(values, list) else []


def _int(value):
    if value in (None, "", False):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return "invalid"


def question_problems(questions, max_questions, where):
    out = []
    questions = questions if isinstance(questions, list) else []
    if len(questions) > max_questions:
        out.append(f"{where}: {len(questions)} questions; the limit is {max_questions}.")
    for qi, q in enumerate(questions, start=1):
        if not isinstance(q, dict):
            continue
        at = f"{where}, question {qi}"
        for field in ("prompt", "explanation", "scenario"):
            n = plain_length(q.get(field))
            if n > QUESTION_LIMITS[field]:
                out.append(f"{at}: the {field} is {n} characters; the limit is {QUESTION_LIMITS[field]}.")
        options = q.get("options") if isinstance(q.get("options"), list) else []
        if q.get("kind") != "true_false":
            if len(options) > QUESTION_LIMITS["options"]:
                out.append(f"{at}: {len(options)} answer options; the limit is {QUESTION_LIMITS['options']}.")
            for oi, option in enumerate(options, start=1):
                n = plain_length(option.get("text")) if isinstance(option, dict) else 0
                if n > QUESTION_LIMITS["option"]:
                    out.append(f"{at}, option {oi}: {n} characters; the limit is {QUESTION_LIMITS['option']}.")
        points = _int(q.get("points"))
        if points is not None and (points == "invalid" or not 1 <= points <= 10):
            out.append(f"{at}: points must be a whole number from 1 to 10.")
    return out


def quiz_setting_problems(raw, where):
    out = []
    raw = raw if isinstance(raw, dict) else {}
    for key, (low, high) in QUIZ_SETTING_RANGES.items():
        value = _int(raw.get(key))
        if value is not None and (value == "invalid" or not low <= value <= high):
            label = {"passingScore": "passing score", "maxAttempts": "maximum attempts", "timeLimitMinutes": "time limit (minutes)"}[key]
            out.append(f"{where}: the {label} must be a whole number from {low} to {high}.")
    n = plain_length(raw.get("title"))
    if n > 160:
        out.append(f"{where}: the title is {n} characters; the limit is 160.")
    return out


def block_problems(blocks):
    """Every limit a list of raw editor blocks exceeds, as readable sentences."""
    out = []
    if not isinstance(blocks, list):
        return out
    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        spec = BLOCK_LIMITS.get(kind)
        if not spec:
            continue
        where = f"Block {index} ({BLOCK_LABELS[kind]})"
        for field, limit in spec.get("fields", {}).items():
            n = plain_length(block.get(field))
            if n > limit:
                out.append(f"{where}: the {_FIELD_NAMES.get(field, field)} is {n:,} characters; the limit is {limit:,}.")
        for field, (max_items, max_len) in spec.get("lists", {}).items():
            values = _non_blank(block.get(field))
            if len(values) > max_items:
                out.append(f"{where}: {len(values)} {_FIELD_NAMES.get(field, field)}; the limit is {max_items}.")
            if max_len:
                for i, v in enumerate(values, start=1):
                    n = plain_length(v)
                    if n > max_len:
                        out.append(f"{where}, {_SINGULAR.get(field, 'item')} {i}: {n} characters; the limit is {max_len}.")
        if "links" in spec:
            max_links, label_len = spec["links"]
            links = block.get("links") if isinstance(block.get("links"), list) else []
            if len(links) > max_links:
                out.append(f"{where}: {len(links)} links; the limit is {max_links}.")
            for i, link in enumerate(links, start=1):
                n = plain_length(link.get("label")) if isinstance(link, dict) else 0
                if n > label_len:
                    out.append(f"{where}, link {i}: the label is {n} characters; the limit is {label_len}.")
        if "questions" in spec:
            out.extend(question_problems(block.get("questions"), spec["questions"], where))
        if kind == "quiz":
            out.extend(quiz_setting_problems({k: v for k, v in block.items() if k != "title"}, where))
        if kind == "assignment":
            values = {}
            for key, (low, high) in ASSIGNMENT_WORD_RANGES.items():
                value = _int(block.get(key))
                values[key] = value
                if value is not None and (value == "invalid" or not low <= value <= high):
                    label = "minimum words" if key == "minWords" else "maximum words"
                    out.append(f"{where}: the {label} must be a whole number from {low:,} to {high:,}.")
            lo, hi = values.get("minWords"), values.get("maxWords")
            if isinstance(lo, int) and isinstance(hi, int) and lo > hi:
                out.append(f"{where}: the minimum words ({lo:,}) is more than the maximum ({hi:,}).")
    return out


def raise_if_over_limits(problems, label):
    if not problems:
        return
    shown = problems[:20]
    more = f" (and {len(problems) - 20} more)" if len(problems) > 20 else ""
    raise ApiError(
        f"{label}: {len(problems)} item{'s' if len(problems) != 1 else ''} over Studio limits, so nothing was saved and "
        f"nothing was cut off. {shown[0]}{more}",
        422, code="validation_error", errors={"limits": shown},
    )


def assert_blocks_within_limits(blocks, label="Content"):
    raise_if_over_limits(block_problems(blocks), label)


def assert_assessment_within_limits(raw, max_questions, label):
    problems = quiz_setting_problems(raw, label) if isinstance(raw, dict) else []
    questions = raw.get("questions") if isinstance(raw, dict) else raw
    problems += question_problems(questions, max_questions, label)
    raise_if_over_limits(problems, label)
