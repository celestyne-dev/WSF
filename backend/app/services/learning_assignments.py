"""Learning expansion Phase 7: written assignments and manual grading.

An `assignment` block in a lesson (short answer, long response, scenario
or practical project) is answered in TEXT. File submissions are not
accepted yet (see the Phases 5-8 report for what that would need). A
learner saves drafts, then explicitly submits; authorised staff
(learning.manage) review each submission as passed, needs revision or not
passed, with optional feedback. When the assignment allows it, "needs
revision" and "not passed" can be answered with a new revision; a passed
assignment is final. No automated or AI grading, no plagiarism tools and
no external processing: the text is stored in WSF's database only.

Privacy: a learner reaches only her own submissions through her own
enrollment; nothing about one learner's answers, status or feedback is
ever part of another learner's payload or any public payload.
"""
import re
from datetime import datetime, timezone

from sqlalchemy import text

from app.extensions import db
from app.models.learning_assignment import REVIEW_DECISIONS, LearningAssignmentSubmission as Sub
from app.utils.responses import ApiError

KINDS = ("short", "long", "scenario", "project")
KIND_LABELS = {"short": "Short answer", "long": "Written response", "scenario": "Scenario", "project": "Practical project"}
MAX_ASSIGNMENTS_PER_LESSON = 3
MAX_BODY_CHARS = 150_000
STATUS_LABELS = {None: "Not started", "draft": "Draft saved", "submitted": "Submitted, awaiting review",
                 "passed": "Passed", "needs_revision": "Revision requested", "not_passed": "Not passed"}
_WORD = re.compile(r"\S+")


def word_count(body):
    return len(_WORD.findall(body or ""))


def sanitize_assignment(block, new_id):
    from app.services.content_blocks import _clean_inline_html, _plain, _stable_id

    def bounded(value, low, high):
        try:
            number = int(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None
        return number if number is not None and low <= number <= high else None

    kind = block.get("kind") if block.get("kind") in KINDS else "long"
    out = {
        "type": "assignment",
        "id": _stable_id(block.get("id"), new_id),
        "title": _plain(block.get("title"), 160),
        "kind": kind,
        "instructions": _clean_inline_html(block.get("instructions") or ""),
        "scenario": _plain(block.get("scenario"), 3000),
        "minWords": bounded(block.get("minWords"), 1, 5000),
        "maxWords": bounded(block.get("maxWords"), 1, 20000),
        "required": block.get("required") is True,
        "allowResubmission": block.get("allowResubmission") is not False,
    }
    if out["minWords"] and out["maxWords"] and out["minWords"] > out["maxWords"]:
        out["maxWords"] = None
    return out


def lesson_assignments(lesson):
    return [b for b in lesson.content or [] if isinstance(b, dict) and b.get("type") == "assignment" and b.get("id")]


def find_assignment(lesson, key):
    block = next((b for b in lesson_assignments(lesson) if b["id"] == key), None)
    if block is None:
        raise ApiError("Assignment not found.", 404, code="not_found")
    return block


def _revisions(enrollment_id, lesson_id, key):
    return (Sub.query.filter_by(enrollment_id=enrollment_id, lesson_id=lesson_id, assignment_key=key)
            .order_by(Sub.revision).all())


def _state(block, lesson, revisions):
    latest = revisions[-1] if revisions else None
    status = latest.status if latest else None
    submitted = any(r.status != "draft" for r in revisions)
    passed = any(r.status == "passed" for r in revisions)
    can_edit = latest is None or latest.status == "draft" or (
        block["allowResubmission"] and latest.status in ("needs_revision", "not_passed"))
    reviewed = next((r for r in reversed(revisions) if r.reviewed_at), None)
    return {
        "lessonId": lesson.id,
        "lessonTitle": lesson.title,
        "key": block["id"],
        "title": block["title"] or KIND_LABELS[block["kind"]],
        "kind": block["kind"],
        "required": block["required"],
        "status": status,
        "statusLabel": STATUS_LABELS[status],
        "revision": latest.revision if latest else 0,
        "submitted": submitted,
        "passed": passed,
        "awaitingReview": status == "submitted",
        "canEdit": can_edit and not passed,
        "feedback": reviewed.feedback if reviewed else None,
        "reviewedAt": reviewed.reviewed_at.isoformat() if reviewed else None,
        "feedbackStatus": reviewed.status if reviewed else None,
    }


def assignment_states(enrollment):
    """Every assignment of the course with this learner's standing — one
    query for all submissions, whatever the number of assignments."""
    program = enrollment.learning_program
    blocks = [(lesson, block) for module in program.modules for lesson in module.lessons for block in lesson_assignments(lesson)]
    if not blocks:
        return []
    rows = Sub.query.filter_by(enrollment_id=enrollment.id).order_by(Sub.revision).all()
    grouped = {}
    for row in rows:
        grouped.setdefault((row.lesson_id, row.assignment_key), []).append(row)
    return [_state(block, lesson, grouped.get((lesson.id, block["id"]), [])) for lesson, block in blocks]


def learner_view(enrollment, lesson, key):
    block = find_assignment(lesson, key)
    revisions = _revisions(enrollment.id, lesson.id, key)
    state = _state(block, lesson, revisions)
    latest = revisions[-1] if revisions else None
    return {
        **state,
        "assignment": {k: block[k] for k in ("title", "kind", "instructions", "scenario", "minWords", "maxWords", "allowResubmission")},
        "body": latest.body if latest else "",
        "history": [{"revision": r.revision, "status": r.status, "statusLabel": STATUS_LABELS[r.status],
                     "submittedAt": r.submitted_at.isoformat() if r.submitted_at else None,
                     "reviewedAt": r.reviewed_at.isoformat() if r.reviewed_at else None, "feedback": r.feedback,
                     "body": r.body} for r in revisions if r.status != "draft"],
    }


def _lock(enrollment):
    db.session.execute(text("SELECT id FROM learning_enrollments WHERE id = :id FOR UPDATE"), {"id": enrollment.id})


def _editable_row(enrollment, lesson, block):
    revisions = _revisions(enrollment.id, lesson.id, block["id"])
    latest = revisions[-1] if revisions else None
    if latest is not None and latest.status == "draft":
        return latest
    if any(r.status == "passed" for r in revisions):
        raise ApiError("This assignment has already been passed.", 409, code="already_passed")
    if latest is not None and latest.status == "submitted":
        raise ApiError("Your submission is waiting for review.", 409, code="awaiting_review")
    if latest is not None and not block["allowResubmission"]:
        raise ApiError("This assignment can't be resubmitted.", 409, code="resubmission_closed")
    row = Sub(enrollment_id=enrollment.id, learning_program_id=enrollment.learning_program_id, lesson_id=lesson.id,
              assignment_key=block["id"], assignment_title=(block["title"] or KIND_LABELS[block["kind"]])[:160],
              revision=(latest.revision + 1) if latest else 1, status="draft", body=latest.body if latest else "")
    db.session.add(row)
    return row


def _clean_body(body):
    if not isinstance(body, str):
        raise ApiError("Write your answer as text.", 422, code="validation_error")
    body = body.replace("\r\n", "\n").replace("\x00", "")
    if len(body) > MAX_BODY_CHARS:
        raise ApiError("This answer is too long.", 422, code="validation_error")
    return body


def save_draft(enrollment, lesson, key, body):
    block = find_assignment(lesson, key)
    _lock(enrollment)
    row = _editable_row(enrollment, lesson, block)
    row.body = _clean_body(body)
    row.word_count = word_count(row.body)
    db.session.commit()
    return learner_view(enrollment, lesson, key)


def submit(enrollment, lesson, key, body):
    """Explicit submission of the current draft (or of `body`)."""
    block = find_assignment(lesson, key)
    _lock(enrollment)
    row = _editable_row(enrollment, lesson, block)
    if body is not None:
        row.body = _clean_body(body)
    row.word_count = word_count(row.body)
    if not row.body.strip():
        raise ApiError("Write your answer before submitting.", 422, code="validation_error")
    if block["minWords"] and row.word_count < block["minWords"]:
        raise ApiError(f"Write at least {block['minWords']} words (you have {row.word_count}).", 422, code="too_short")
    if block["maxWords"] and row.word_count > block["maxWords"]:
        raise ApiError(f"Keep it to {block['maxWords']} words (you have {row.word_count}).", 422, code="too_long")
    row.status = "submitted"
    row.submitted_at = datetime.now(timezone.utc)
    db.session.flush()
    return row


# --- staff ------------------------------------------------------------------------------


def staff_payload(row, include_body=True):
    user = row.enrollment.user if row.enrollment is not None else None
    out = {
        "id": row.id,
        "programId": row.learning_program_id,
        "lessonId": row.lesson_id,
        "lessonTitle": row.lesson.title if row.lesson is not None else "Removed lesson",
        "assignmentKey": row.assignment_key,
        "assignmentTitle": row.assignment_title,
        "revision": row.revision,
        "status": row.status,
        "statusLabel": STATUS_LABELS[row.status],
        "learner": user.full_name if user else None,
        "learnerEmail": user.email if user else None,
        "wordCount": row.word_count,
        "submittedAt": row.submitted_at.isoformat() if row.submitted_at else None,
        "reviewedAt": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "reviewer": row.reviewer.full_name if row.reviewer is not None else None,
        "feedback": row.feedback,
    }
    if include_body:
        out["body"] = row.body
        block = None
        if row.lesson is not None:
            block = next((b for b in lesson_assignments(row.lesson) if b["id"] == row.assignment_key), None)
        out["assignment"] = block
        out["history"] = [{**staff_payload(r, include_body=False), "body": r.body}
                          for r in _revisions(row.enrollment_id, row.lesson_id, row.assignment_key)
                          if r.id != row.id and r.status != "draft"]
    return out


def review(row, decision, feedback, reviewer):
    if decision not in REVIEW_DECISIONS:
        raise ApiError("Choose passed, needs revision or not passed.", 422, code="validation_error")
    latest = _revisions(row.enrollment_id, row.lesson_id, row.assignment_key)[-1]
    if latest.id != row.id:
        raise ApiError("A newer revision exists; review that one.", 409, code="not_latest")
    if row.status == "draft":
        raise ApiError("This answer has not been submitted.", 409, code="not_submitted")
    feedback = feedback.strip() if isinstance(feedback, str) else ""
    if len(feedback) > 20000:
        raise ApiError("Feedback is too long.", 422, code="validation_error")
    row.status = decision
    row.feedback = feedback or None
    row.reviewed_at = datetime.now(timezone.utc)
    row.reviewer_id = reviewer.id
    db.session.flush()
    return row
