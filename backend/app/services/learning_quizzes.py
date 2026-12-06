"""Learning expansion Phase 6: graded assessments at every level, on ONE
engine shared with the existing final assessment.

Where assessments live (no second system, no new authoring surface):
    lesson quiz        a `quiz` block in a lesson's content (one per lesson)
    module assessment  learning_modules.assessment (JSON)
    final assessment   the existing learning_programs.final_assessment +
                       final_assessment_required / _passing_score, with the
                       new options in final_assessment_settings (JSON)
Knowledge checks stay what they were: instant feedback, never graded.

An assessment is addressed by (scope, owner id, key):
    ("lesson", lesson_id, quiz block id) / ("module", module_id, "module") /
    ("final", None, "final")

Settings (sanitize_settings), with the approved defaults:
    passingScore 70 · maxAttempts None (unlimited) · scorePolicy "best"
    shuffleQuestions / shuffleOptions off · timeLimitMinutes None
    feedback "correctness" ("score" | "correctness" | "full")
    allowRetakeAfterPass True · required False (final: final_assessment_required)

Integrity:
  * Scoring is server-side only; questions go out through public_question
    (no correct flags, no explanations) and in the order the server chose.
  * An attempt is a SESSION first (learning_assessment_sessions): started
    by the server, holding the question/option order, the deadline and the
    learner's autosaved answers. Submitting flips the session from "open"
    to "submitted" with a conditional UPDATE, so a double click or a
    replayed request can never record two attempts or exceed the limit.
    The enrollment row is locked while starting and submitting.
  * A time limit is enforced by the server: answers saved after the
    deadline (plus 60 s grace for network delay) are ignored, and a late
    submission is graded on the answers saved in time.
  * Each graded attempt stores the version hash of the questions it was
    taken on (learning_assessment_versions keeps that exact question set),
    the score, outcome and per-question right/wrong, never the learner's
    answers. Editing a published question therefore never rewrites history;
    Studio shows which attempts were taken on an earlier version.
  * Existing final-assessment attempts are kept as they are (scope "final",
    no version recorded).
"""
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.extensions import db
from app.services.content_blocks import public_question
from app.utils.responses import ApiError

SCOPES = ("lesson", "module", "final")
FEEDBACK_MODES = ("score", "correctness", "full")
SCORE_POLICIES = ("best", "latest")
DEFAULT_PASSING_SCORE = 70
MAX_QUIZ_QUESTIONS = 25
GRACE_SECONDS = 60

DEFAULT_SETTINGS = {
    "title": "",
    "instructions": "",
    "required": False,
    "passingScore": DEFAULT_PASSING_SCORE,
    "maxAttempts": None,
    "scorePolicy": "best",
    "shuffleQuestions": False,
    "shuffleOptions": False,
    "timeLimitMinutes": None,
    "feedback": "correctness",
    "allowRetakeAfterPass": True,
}


def _int_or_none(value, low, high):
    if value in (None, "", False):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def sanitize_settings(raw, *, defaults=None):
    """Settings in a stable shape. Unknown keys are dropped; bad values fall
    back to the defaults (the API layer reports hard errors separately)."""
    from app.services.content_blocks import _clean_inline_html, _plain

    base = {**DEFAULT_SETTINGS, **(defaults or {})}
    raw = raw if isinstance(raw, dict) else {}
    out = dict(base)
    if "title" in raw:
        out["title"] = _plain(raw.get("title"), 160)
    if "instructions" in raw:
        out["instructions"] = _clean_inline_html(raw.get("instructions") or "")
    if "required" in raw:
        out["required"] = raw.get("required") is True
    if "passingScore" in raw:
        out["passingScore"] = _int_or_none(raw.get("passingScore"), 1, 100) or base["passingScore"]
    if "maxAttempts" in raw:
        out["maxAttempts"] = _int_or_none(raw.get("maxAttempts"), 1, 50)
    if raw.get("scorePolicy") in SCORE_POLICIES:
        out["scorePolicy"] = raw["scorePolicy"]
    for key in ("shuffleQuestions", "shuffleOptions"):
        if key in raw:
            out[key] = raw.get(key) is True
    if "timeLimitMinutes" in raw:
        out["timeLimitMinutes"] = _int_or_none(raw.get("timeLimitMinutes"), 1, 240)
    if raw.get("feedback") in FEEDBACK_MODES:
        out["feedback"] = raw["feedback"]
    if "allowRetakeAfterPass" in raw:
        out["allowRetakeAfterPass"] = raw.get("allowRetakeAfterPass") is not False
    return out


def sanitize_assessment(raw):
    """A module assessment / lesson quiz definition: settings + questions."""
    from app.services.content_blocks import sanitize_questions

    raw = raw if isinstance(raw, dict) else {}
    settings = sanitize_settings(raw)
    return {**settings, "questions": sanitize_questions(raw.get("questions"), MAX_QUIZ_QUESTIONS)}


def assessment_public_summary(definition):
    settings = sanitize_settings(definition)
    summary = {k: settings[k] for k in ("title", "instructions", "required", "passingScore", "maxAttempts", "scorePolicy",
                                        "timeLimitMinutes")}
    summary["questionCount"] = len(definition.get("questions") or [])
    return summary


def version_hash(questions):
    """Hash of everything that changes what an answer means."""
    canonical = [
        {"id": q.get("id"), "kind": q.get("kind"), "prompt": q.get("prompt"), "scenario": q.get("scenario") or "",
         "points": q.get("points") or 1,
         "options": [{"id": o.get("id"), "text": o.get("text"), "correct": bool(o.get("correct"))} for o in q.get("options") or []]}
        for q in questions or []
    ]
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _store_version(digest, questions):
    db.session.execute(
        text("INSERT INTO learning_assessment_versions (version_hash, questions, created_at) "
             "VALUES (:h, CAST(:q AS JSON), now()) ON CONFLICT (version_hash) DO NOTHING"),
        {"h": digest, "q": json.dumps(questions)},
    )


# --- locating assessments ------------------------------------------------------------


class Assessment:
    """One resolved assessment of a program: where it lives and its definition."""

    def __init__(self, scope, key, title, settings, questions, lesson=None, module=None):
        self.scope, self.key, self.lesson, self.module = scope, key, lesson, module
        self.settings, self.questions = settings, questions
        self.title = title

    @property
    def owner_id(self):
        return self.lesson.id if self.lesson is not None else self.module.id if self.module is not None else None

    def ident(self):
        return {"scope": self.scope, "key": self.key, "lessonId": self.lesson.id if self.lesson is not None else None,
                "moduleId": self.module.id if self.module is not None else None}


def final_settings(program):
    stored = program.final_assessment_settings if isinstance(program.final_assessment_settings, dict) else {}
    settings = sanitize_settings(stored)
    # The legacy columns stay authoritative for these two.
    settings["required"] = bool(program.final_assessment_required)
    settings["passingScore"] = program.final_assessment_passing_score
    return settings


def program_assessments(program):
    """Every graded assessment of the program, in curriculum order."""
    found = []
    for module in program.modules:
        for lesson in module.lessons:
            for block in lesson.content or []:
                if isinstance(block, dict) and block.get("type") == "quiz" and block.get("questions"):
                    settings = sanitize_settings(block)
                    found.append(Assessment("lesson", block.get("id"), settings["title"] or f"{lesson.title}: quiz",
                                            settings, block["questions"], lesson=lesson, module=module))
                    break  # one quiz per lesson
        assessment = module.assessment if isinstance(getattr(module, "assessment", None), dict) else None
        if assessment and assessment.get("questions"):
            settings = sanitize_settings(assessment)
            found.append(Assessment("module", "module", settings["title"] or f"{module.title}: module assessment",
                                    settings, assessment["questions"], module=module))
    if program.final_assessment:
        settings = final_settings(program)
        found.append(Assessment("final", "final", settings["title"] or "Final assessment", settings,
                                program.final_assessment))
    return found


def find_assessment(program, scope, lesson_id=None, module_id=None, key=None):
    for assessment in program_assessments(program):
        if assessment.scope != scope:
            continue
        if scope == "lesson" and (assessment.lesson.id != lesson_id or (key and assessment.key != key)):
            continue
        if scope == "module" and assessment.module.id != module_id:
            continue
        return assessment
    raise ApiError("Assessment not found.", 404, code="not_found")


# --- attempts and recorded results -----------------------------------------------------


def _attempt_filter(query, enrollment, assessment):
    from app.models.learning_enrollment import LearningAssessmentAttempt as A

    query = query.filter(A.enrollment_id == enrollment.id, A.scope == assessment.scope)
    if assessment.scope == "lesson":
        return query.filter(A.lesson_id == assessment.lesson.id, A.assessment_key == assessment.key)
    if assessment.scope == "module":
        return query.filter(A.module_id == assessment.module.id)
    return query


def attempts_for(enrollment, assessment):
    from app.models.learning_enrollment import LearningAssessmentAttempt as A

    return _attempt_filter(A.query, enrollment, assessment).order_by(A.submitted_at, A.id).all()


def recorded_result(attempts, settings):
    """(score or None, passed) under the score policy. Best: the highest
    score, passed if any attempt passed. Latest: the newest attempt."""
    if not attempts:
        return None, False
    if settings.get("scorePolicy") == "latest":
        last = attempts[-1]
        return last.score, bool(last.passed)
    return max(a.score for a in attempts), any(a.passed for a in attempts)


def learner_state(enrollment, assessment, attempts=None, open_session=None):
    attempts = attempts_for(enrollment, assessment) if attempts is None else attempts
    settings = assessment.settings
    score, passed = recorded_result(attempts, settings)
    if assessment.scope == "final" and enrollment.final_assessment_passed_at is not None and settings["scorePolicy"] == "best":
        passed = True  # legacy: a first pass recorded before attempts existed counts
        score = max(score or 0, enrollment.final_assessment_best_score or 0)
    limit = settings.get("maxAttempts")
    remaining = None if limit is None else max(0, limit - len(attempts))
    can_start = (remaining is None or remaining > 0) and (settings.get("allowRetakeAfterPass", True) or not passed)
    return {
        **assessment.ident(),
        "title": assessment.title,
        "instructions": settings.get("instructions") or "",
        "required": bool(settings.get("required")),
        "questionCount": len(assessment.questions),
        "passingScore": settings["passingScore"],
        "maxAttempts": limit,
        "attemptsUsed": len(attempts),
        "attemptsRemaining": remaining,
        "scorePolicy": settings["scorePolicy"],
        "timeLimitMinutes": settings.get("timeLimitMinutes"),
        "feedback": settings["feedback"],
        "recordedScore": score,
        "passed": passed,
        "canStart": can_start,
        "lastAttemptAt": attempts[-1].submitted_at.isoformat() if attempts else None,
        "openSessionId": open_session.id if open_session is not None else None,
    }


def assessment_passed(enrollment, assessment):
    return learner_state(enrollment, assessment)["passed"]


# --- sessions --------------------------------------------------------------------------


def _lock_enrollment(enrollment):
    db.session.execute(text("SELECT id FROM learning_enrollments WHERE id = :id FOR UPDATE"), {"id": enrollment.id})


def _session_filter(enrollment, assessment):
    from app.models.learning_assessment import LearningAssessmentSession as S

    query = S.query.filter(S.enrollment_id == enrollment.id, S.scope == assessment.scope, S.status == "open")
    if assessment.scope == "lesson":
        return query.filter(S.lesson_id == assessment.lesson.id, S.assessment_key == assessment.key)
    if assessment.scope == "module":
        return query.filter(S.module_id == assessment.module.id)
    return query


def _now():
    return datetime.now(timezone.utc)


def _expired(session, now=None):
    return session.expires_at is not None and (now or _now()) > session.expires_at + timedelta(seconds=GRACE_SECONDS)


def session_payload(session, assessment):
    by_id = {q["id"]: q for q in assessment.questions if isinstance(q, dict) and q.get("id")}
    questions = []
    for qid in session.question_order or []:
        question = by_id.get(qid)
        if question is None:
            continue
        public = public_question(question)
        order = (session.option_order or {}).get(qid)
        if order:
            options = {o["id"]: o for o in public.get("options") or []}
            public["options"] = [options[o] for o in order if o in options]
        if question.get("scenario"):
            public["scenario"] = question["scenario"]
        public["points"] = question.get("points") or 1
        questions.append(public)
    return {
        "sessionId": session.id,
        **assessment.ident(),
        "title": assessment.title,
        "instructions": assessment.settings.get("instructions") or "",
        "questions": questions,
        "answers": session.draft_answers or {},
        "startedAt": session.started_at.isoformat(),
        "expiresAt": session.expires_at.isoformat() if session.expires_at else None,
        "timeLimitMinutes": assessment.settings.get("timeLimitMinutes"),
        "versionChanged": session.version_hash != version_hash(assessment.questions),
    }


def start_session(enrollment, assessment):
    """Returns the learner's open attempt (resuming it, with saved answers)
    or starts a new one if the attempt rules allow."""
    from app.models.learning_assessment import LearningAssessmentSession

    _lock_enrollment(enrollment)
    open_session = _session_filter(enrollment, assessment).first()
    if open_session is not None:
        if _expired(open_session) or open_session.version_hash != version_hash(assessment.questions):
            # Out of time, or the questions changed since it started: grade
            # what was saved in time (a changed question set can't be
            # graded fairly, so that attempt is closed without a score).
            if open_session.version_hash == version_hash(assessment.questions):
                _grade_session(enrollment, assessment, open_session, open_session.draft_answers or {}, "expired")
            else:
                open_session.status = "abandoned"
                open_session.draft_answers = None  # never graded or shown again (C2: data minimisation)
            db.session.flush()
        else:
            return open_session
    state = learner_state(enrollment, assessment)
    if not state["canStart"]:
        if state["attemptsRemaining"] == 0:
            raise ApiError("You have used every attempt for this assessment.", 409, code="no_attempts_left")
        raise ApiError("You have already passed this assessment.", 409, code="already_passed")
    settings = assessment.settings
    ids = [q["id"] for q in assessment.questions if isinstance(q, dict) and q.get("id")]
    rng = random.SystemRandom()
    if settings.get("shuffleQuestions"):
        rng.shuffle(ids)
    option_order = {}
    if settings.get("shuffleOptions"):
        for q in assessment.questions:
            if q.get("kind") != "true_false":
                order = [o["id"] for o in q.get("options") or []]
                rng.shuffle(order)
                option_order[q["id"]] = order
    digest = version_hash(assessment.questions)
    _store_version(digest, assessment.questions)
    now = _now()
    limit = settings.get("timeLimitMinutes")
    session = LearningAssessmentSession(
        enrollment_id=enrollment.id, learning_program_id=enrollment.learning_program_id, scope=assessment.scope,
        lesson_id=assessment.lesson.id if assessment.lesson is not None else None,
        module_id=assessment.module.id if assessment.module is not None else None,
        assessment_key=assessment.key, version_hash=digest, status="open", started_at=now,
        expires_at=now + timedelta(minutes=limit) if limit else None,
        question_order=ids, option_order=option_order or None, draft_answers={},
    )
    db.session.add(session)
    db.session.flush()
    return session


def _clean_answers(answers, assessment):
    if not isinstance(answers, dict):
        raise ApiError("answers must be an object.", 422, code="validation_error")
    valid = {q["id"]: {o["id"] for o in q.get("options") or []} for q in assessment.questions if q.get("id")}
    out = {}
    for qid, value in answers.items():
        if qid not in valid:
            continue
        chosen = [value] if isinstance(value, str) else value if isinstance(value, list) else []
        out[qid] = [c for c in chosen if isinstance(c, str) and c in valid[qid]][:20]
    return out


def save_draft(enrollment, session, assessment, answers):
    if session.status != "open":
        raise ApiError("This attempt has already been submitted.", 409, code="already_submitted")
    if _expired(session):
        raise ApiError("Time is up for this attempt; answers saved before the deadline will be graded.", 409,
                       code="time_expired")
    session.draft_answers = _clean_answers(answers, assessment)
    session.updated_at = _now()


def grade(questions, answers):
    from app.services.learning_assessments import grade_question

    results, earned, total = [], 0, 0
    for question in questions:
        points = question.get("points") or 1
        correct, correct_ids, _ = grade_question(question, answers)
        total += points
        earned += points if correct else 0
        results.append({"questionId": question.get("id"), "correct": correct, "points": points,
                        "correctOptionIds": sorted(correct_ids), "explanation": question.get("explanation") or None})
    score = round(100 * earned / total) if total else 0
    return score, earned, total, results


def _feedback(results, mode):
    if mode == "score":
        return []
    if mode == "correctness":
        return [{"questionId": r["questionId"], "correct": r["correct"]} for r in results]
    return [{k: r[k] for k in ("questionId", "correct", "correctOptionIds", "explanation")} for r in results]


def _grade_session(enrollment, assessment, session, answers, final_status):
    from app.models.learning_enrollment import LearningAssessmentAttempt

    # Conditional flip: exactly one caller wins; a replay changes nothing.
    flipped = db.session.execute(
        text("UPDATE learning_assessment_sessions SET status = :s, submitted_at = now() WHERE id = :id AND status = 'open'"),
        {"s": final_status, "id": session.id},
    ).rowcount
    if not flipped:
        raise ApiError("This attempt has already been submitted.", 409, code="already_submitted")
    score, earned, total, results = grade(assessment.questions, answers)
    settings = assessment.settings
    passed = score >= settings["passingScore"]
    attempt = LearningAssessmentAttempt(
        enrollment_id=enrollment.id, learning_program_id=enrollment.learning_program_id, score=score, passed=passed,
        passing_score=settings["passingScore"], question_count=len(assessment.questions), scope=assessment.scope,
        lesson_id=assessment.lesson.id if assessment.lesson is not None else None,
        module_id=assessment.module.id if assessment.module is not None else None,
        assessment_key=assessment.key, version_hash=session.version_hash, points_earned=earned, points_total=total,
        results=[{"questionId": r["questionId"], "correct": r["correct"], "points": r["points"]} for r in results],
    )
    db.session.add(attempt)
    db.session.execute(text("UPDATE learning_assessment_sessions SET draft_answers = NULL WHERE id = :id"), {"id": session.id})
    if assessment.scope == "final":
        # The enrollment's legacy summary columns stay maintained.
        if enrollment.final_assessment_best_score is None or score > enrollment.final_assessment_best_score:
            enrollment.final_assessment_best_score = score
        if passed and enrollment.final_assessment_passed_at is None:
            enrollment.final_assessment_passed_at = _now()
    db.session.flush()
    return attempt, results


def submit_session(enrollment, session, assessment, answers):
    """Grades the attempt once. Answers given after the deadline are ignored
    in favour of the answers saved in time."""
    _lock_enrollment(enrollment)
    db.session.refresh(session)
    if session.status != "open":
        raise ApiError("This attempt has already been submitted.", 409, code="already_submitted")
    if session.version_hash != version_hash(assessment.questions):
        session.status = "abandoned"
        session.draft_answers = None  # never graded or shown again (C2: data minimisation)
        db.session.flush()
        raise ApiError("This assessment was updated while you were taking it. Please start it again.", 409,
                       code="assessment_changed")
    late = _expired(session)
    use = session.draft_answers or {} if late else _clean_answers(answers, assessment)
    attempt, results = _grade_session(enrollment, assessment, session, use, "expired" if late else "submitted")
    state = learner_state(enrollment, assessment)
    return {
        "score": attempt.score,
        "passed": attempt.passed,
        "passingScore": attempt.passing_score,
        "late": late,
        "results": _feedback(results, assessment.settings["feedback"]),
        "feedback": assessment.settings["feedback"],
        "state": state,
    }


def grade_direct(enrollment, assessment, answers):
    """The pre-Phase 6 final-assessment endpoint (answers in one request).
    Kept for compatibility; refused where it would bypass a time limit."""
    if assessment.settings.get("timeLimitMinutes"):
        raise ApiError("Start this timed assessment first.", 409, code="session_required")
    session = start_session(enrollment, assessment)
    return submit_session(enrollment, session, assessment, answers)


def attempt_history(enrollment, assessment):
    current = version_hash(assessment.questions)
    return [{
        "score": a.score, "passed": a.passed, "passingScore": a.passing_score,
        "submittedAt": a.submitted_at.isoformat() if a.submitted_at else None,
        "earlierVersion": a.version_hash is not None and a.version_hash != current,
        "versionRecorded": a.version_hash is not None,
    } for a in attempts_for(enrollment, assessment)]
