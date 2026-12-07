"""First-party WSF learner enrollment & lesson-progress tracking — the
actual eligibility/completion logic behind
app/api/v1/learning_enrollments.py (self-service) and the read-only
enrollment-listing endpoint added to app/api/v1/learning.py (staff).

Relevant for a LearningProgram whose access_type is "free" or
"circle_only" — an "external" or "product" program is never internally
enrollable — see enroll()'s explicit rejection of those two access types
(spec: never infer entitlement from a Product relationship, never create
an enrollment merely because someone clicked an external link). Program-
content eligibility (free always, circle_only only with current WSF
Circle access) is decided exclusively by
app/services/learning_access.py's can_access_program_content() /
curriculum_access_state() — this module never re-derives Circle
entitlement itself.

Completion is derived from the program's CURRENT lesson set and is never
persisted as a percentage — only `completed_at` is a stored fact, and it
is only ever set/cleared as the direct result of the LEARNER's own
mark-complete/mark-incomplete action (see mark_lesson_complete/
mark_lesson_incomplete below) — never as a side effect of an editor's
curriculum update (app/api/v1/learning.py's AdminLearningCurriculumResource
never calls into this module at all), so a learner who already earned
completion keeps it even after new lessons are added later.
"""
from datetime import datetime, timezone

from app.extensions import db
from app.models.learning import LearningProgram
from app.models.learning_enrollment import LearningEnrollment, LearningLessonProgress
from app.services.learning_access import can_access_program_content, curriculum_access_state, open_to_enrolled
from app.services.learning_assessments import assessment_gates_completion, assessment_summary, attempt_count
from app.services.learning_catalog import next_lesson_id
from app.services.learning_certificates import issue_certificate_if_eligible, program_issues_certificates
from app.utils.responses import ApiError


def fetch_program_or_404(program_id):
    program = db.session.get(LearningProgram, program_id)
    if program is None:
        raise ApiError("Learning program not found.", 404, code="not_found")
    return program


def _current_lesson_ids(program):
    return [lesson.id for module in program.modules for lesson in module.lessons]


def progress_summary(enrollment, program=None):
    program = program or enrollment.learning_program
    lesson_ids = set(_current_lesson_ids(program))
    total = len(lesson_ids)
    completed = sum(1 for p in enrollment.lesson_progress if p.lesson_id in lesson_ids)
    percent = round((completed / total) * 100) if total else 0
    return {"completed_lessons": completed, "total_lessons": total, "progress_percent": percent}


def enroll(program, user):
    """Never silently enrolls an external/product program — each gets its
    own distinct, clearly-coded rejection so the caller can show the
    right message rather than a generic failure. circle_only additionally
    requires can_access_program_content() (app/services/learning_access.py
    — the one central Learning content-eligibility rule, itself built on
    app/services/circle.py's has_circle_access()) BEFORE touching any
    existing enrollment row — denied access creates/reactivates nothing,
    matching free's own "no partial side effects on rejection" behavior.
    """
    if program.status != "published":
        raise ApiError("Learning program not found.", 404, code="not_found")
    if program.access_type == "external":
        raise ApiError(
            "This program uses external enrollment — WSF does not manage enrollment for it here.",
            422,
            code="external_enrollment",
        )
    if program.access_type == "product" and not can_access_program_content(program, user):
        # Only an active Lifetime member enrolls in an eligible product
        # program without buying it — a normal enrollment, never an Order
        # or payment. Everyone else keeps the Shop path.
        raise ApiError(
            "This program's access is handled through the Shop — purchase or access is managed separately.",
            422,
            code="product_enrollment",
        )
    if program.access_type == "circle_only" and not can_access_program_content(program, user):
        raise ApiError(
            "Active WSF Circle membership is required to enroll in this program.", 403, code="circle_required"
        )

    existing = LearningEnrollment.query.filter_by(learning_program_id=program.id, user_id=user.id).first()
    if existing and existing.status == "active":
        return existing, False

    if existing:
        existing.status = "active"
        existing.withdrawn_at = None
        enrollment = existing
    else:
        enrollment = LearningEnrollment(
            learning_program_id=program.id, user_id=user.id, status="active", enrolled_at=datetime.now(timezone.utc)
        )
        db.session.add(enrollment)

    db.session.commit()
    return enrollment, True


def fetch_protected_curriculum(enrollment):
    """The actual protected-curriculum check behind
    GET /learning-enrollments/{id}/curriculum (spec section H) — raises
    the same reason codes app/services/learning_access.py's
    curriculum_access_state produces, mapped to their HTTP status, so a
    denial here and the owner payload's `access_reason` always agree.
    Returns the owning Program on success; the route dumps its modules
    with the FULL curriculum schema (content, external_url, safe
    article/resource refs) since access has already been verified.
    """
    can_access, reason = curriculum_access_state(enrollment, enrollment.user)
    if not can_access:
        if reason == "enrollment_withdrawn":
            raise ApiError("This enrollment has been withdrawn.", 409, code="enrollment_withdrawn")
        if reason == "program_unavailable":
            raise ApiError("This learning program is no longer available.", 409, code="program_unavailable")
        if reason == "circle_required":
            raise ApiError(
                "Active WSF Circle membership is required to access this curriculum.", 403, code="circle_required"
            )

        raise ApiError("You do not have access to this curriculum.", 403, code="access_denied")
    return enrollment.learning_program


def withdraw(enrollment, user):
    if enrollment.user_id != user.id:
        raise ApiError("You do not have permission to withdraw this enrollment.", 403, code="forbidden")
    if enrollment.status == "withdrawn":
        return enrollment

    enrollment.status = "withdrawn"
    enrollment.withdrawn_at = datetime.now(timezone.utc)
    db.session.commit()
    return enrollment


def _check_progress_allowed(enrollment, lesson):
    program = enrollment.learning_program
    if enrollment.status != "active":
        raise ApiError(
            "This enrollment has been withdrawn — reactivate it to update lesson progress.",
            409,
            code="enrollment_withdrawn",
        )
    if not open_to_enrolled(program):
        raise ApiError("This learning program is no longer available.", 409, code="program_unavailable")
    # The critical cross-program guard (spec: "a learner must never mark a
    # lesson complete through an enrollment belonging to another program").
    if lesson.module is None or lesson.module.learning_program_id != enrollment.learning_program_id:
        raise ApiError("This lesson does not belong to this enrollment's program.", 403, code="forbidden")
    # Phase 7: optional sequential unlocking (off by default).
    from app.services.learning_progression import lesson_lock_reason

    reason = lesson_lock_reason(enrollment, lesson)
    if reason:
        raise ApiError(reason, 409, code="lesson_locked")
    # The same central Learning content-eligibility rule the enrollment/
    # curriculum endpoints use (app/services/learning_access.py) — never
    # touches any existing LearningLessonProgress row or completed_at on
    # denial, since the enrollment and its earned progress are historical
    # learner records (spec section F/I). This also closes the edge case
    # where a historical/invalid enrollment row exists against an
    # external/product program: such a program is never internally
    # accessible regardless of the enrollment row's mere existence.
    if not can_access_program_content(program, enrollment.user):
        if program.access_type == "circle_only":
            raise ApiError(
                "Active WSF Circle membership is required to update progress in this program.",
                403,
                code="circle_required",
            )
        raise ApiError(
            "You do not have access to update progress in this program.", 403, code="access_denied"
        )


def record_lesson_visit(enrollment, lesson):
    """Remember the lesson as the learner's resume point. Same guards as
    progress (own active enrollment, lesson in this program, access), but
    it never creates a completion row or touches completed_at."""
    _check_progress_allowed(enrollment, lesson)
    enrollment.last_lesson_id = lesson.id
    enrollment.last_accessed_at = datetime.now(timezone.utc)
    db.session.commit()


def completion_requirements_met(enrollment, summary):
    """THE course-completion rule. Without completion rules (every course
    before Phase 7): every current lesson complete AND, only when the
    Program requires a final assessment that has questions, a passing
    score. With rules, the configured requirements of
    app/services/learning_progression.py. Lifetime/Circle change access,
    never this rule."""
    from app.services.learning_progression import requirements_met, sanitize_rules

    if sanitize_rules(enrollment.completion_rules) or sanitize_rules(enrollment.learning_program.completion_rules):
        return requirements_met(enrollment, summary)
    lessons_done = summary["total_lessons"] > 0 and summary["completed_lessons"] >= summary["total_lessons"]
    if not lessons_done:
        return False
    if assessment_gates_completion(enrollment.learning_program):
        if enrollment.final_assessment_passed_at is None:
            return False
        # Phase 6: under the "latest score" policy the newest attempt decides.
        from app.services.learning_quizzes import assessment_passed, find_assessment

        return assessment_passed(enrollment, find_assessment(enrollment.learning_program, "final"))
    return True


def _apply_completion(enrollment, summary):
    if completion_requirements_met(enrollment, summary):
        if enrollment.completed_at is None:
            enrollment.completed_at = datetime.now(timezone.utc)
        # Backend-authoritative, idempotent certificate issuance in the same
        # transaction as completion (no-op unless the program opted in).
        issue_certificate_if_eligible(enrollment)


def mark_lesson_complete(enrollment, lesson):
    _check_progress_allowed(enrollment, lesson)
    program = enrollment.learning_program

    if not any(p.lesson_id == lesson.id for p in enrollment.lesson_progress):
        enrollment.lesson_progress.append(LearningLessonProgress(lesson_id=lesson.id))

    summary = progress_summary(enrollment, program)
    _apply_completion(enrollment, summary)

    db.session.commit()
    return summary


def mark_lesson_incomplete(enrollment, lesson):
    _check_progress_allowed(enrollment, lesson)
    program = enrollment.learning_program

    existing = next((p for p in enrollment.lesson_progress if p.lesson_id == lesson.id), None)
    if existing is not None:
        enrollment.lesson_progress.remove(existing)

    summary = progress_summary(enrollment, program)
    from app.services.learning_progression import effective_rules

    still_complete = (summary["total_lessons"] > 0 and summary["completed_lessons"] >= summary["total_lessons"]) or \
        not effective_rules(enrollment)["requireAllLessons"]
    if not still_complete and enrollment.completed_at is not None:
        enrollment.completed_at = None

    db.session.commit()
    return summary


def submit_final_assessment(enrollment, answers):
    """Grades the optional final assessment for the learner's own active,
    accessible enrollment, then re-applies the completion rule (a pass may
    complete the course and issue its certificate). Since Phase 6 this
    goes through the shared assessment engine, so attempt limits, the score
    policy and the feedback setting apply here too."""
    from app.services.learning_quizzes import find_assessment, grade_direct

    program = fetch_protected_curriculum(enrollment)
    if not program.final_assessment:
        raise ApiError("This course has no final assessment.", 404, code="not_found")
    if not isinstance(answers, dict):
        raise ApiError("answers must be an object.", 422, code="validation_error")
    outcome = grade_direct(enrollment, find_assessment(program, "final"), answers)
    result = {"score": outcome["score"], "passed": outcome["passed"], "passingScore": outcome["passingScore"],
              "results": outcome["results"], "feedback": outcome["feedback"], "state": outcome["state"]}
    summary = progress_summary(enrollment)
    _apply_completion(enrollment, summary)
    db.session.commit()
    return {**result, "completed": enrollment.completed_at is not None, **summary}


# --- Phase 6: graded assessments at every level -----------------------------------------


def _assessment_for(enrollment, scope, lesson_id=None, module_id=None, key=None):
    from app.services.learning_quizzes import SCOPES, find_assessment

    if scope not in SCOPES:
        raise ApiError("Unknown assessment.", 422, code="validation_error")
    program = fetch_protected_curriculum(enrollment)
    if enrollment.status != "active":
        raise ApiError("This enrollment has been withdrawn.", 409, code="enrollment_withdrawn")
    assessment = find_assessment(program, scope, lesson_id=lesson_id, module_id=module_id, key=key)
    if assessment.lesson is not None:
        _check_progress_allowed(enrollment, assessment.lesson)
    return assessment


def assessment_states(enrollment):
    """Every graded assessment of the course with this learner's standing,
    from two queries (attempts and open sessions), whatever their number."""
    from app.models.learning_assessment import LearningAssessmentSession
    from app.models.learning_enrollment import LearningAssessmentAttempt
    from app.services.learning_quizzes import learner_state, program_assessments

    program = enrollment.learning_program
    assessments = program_assessments(program)
    if not assessments:
        return []
    attempts = LearningAssessmentAttempt.query.filter_by(enrollment_id=enrollment.id).order_by(
        LearningAssessmentAttempt.submitted_at, LearningAssessmentAttempt.id).all()
    sessions = LearningAssessmentSession.query.filter_by(enrollment_id=enrollment.id, status="open").all()

    def matches(row, a):
        if row.scope != a.scope:
            return False
        if a.scope == "lesson":
            return row.lesson_id == a.lesson.id and row.assessment_key == a.key
        if a.scope == "module":
            return row.module_id == a.module.id
        return True

    return [learner_state(enrollment, a, [r for r in attempts if matches(r, a)],
                          next((x for x in sessions if matches(x, a)), None)) for a in assessments]


def start_assessment(enrollment, scope, lesson_id=None, module_id=None, key=None):
    from app.services.learning_quizzes import session_payload, start_session

    assessment = _assessment_for(enrollment, scope, lesson_id, module_id, key)
    session = start_session(enrollment, assessment)
    payload = session_payload(session, assessment)
    db.session.commit()
    return payload


def _owned_session(enrollment, session_id):
    from app.models.learning_assessment import LearningAssessmentSession

    session = db.session.get(LearningAssessmentSession, session_id)
    if session is None or session.enrollment_id != enrollment.id:
        raise ApiError("Attempt not found.", 404, code="not_found")
    return session


def save_assessment_answers(enrollment, session_id, answers):
    from app.services.learning_quizzes import save_draft

    session = _owned_session(enrollment, session_id)
    assessment = _assessment_for(enrollment, session.scope, session.lesson_id, session.module_id, session.assessment_key)
    save_draft(enrollment, session, assessment, answers)
    db.session.commit()
    return {"saved": True}


def submit_assessment(enrollment, session_id, answers):
    from app.services.learning_quizzes import submit_session

    session = _owned_session(enrollment, session_id)
    assessment = _assessment_for(enrollment, session.scope, session.lesson_id, session.module_id, session.assessment_key)
    try:
        result = submit_session(enrollment, session, assessment, answers)
    except ApiError:
        db.session.commit()  # keep an "abandoned" mark for a changed assessment
        raise
    summary = progress_summary(enrollment)
    _apply_completion(enrollment, summary)
    db.session.commit()
    return {**result, "completed": enrollment.completed_at is not None, **summary}


def assessment_history(enrollment, scope, lesson_id=None, module_id=None, key=None):
    from app.services.learning_quizzes import attempt_history

    return attempt_history(enrollment, _assessment_for(enrollment, scope, lesson_id, module_id, key))


_NO_PREFETCH = object()


def serialize_enrollment_for_owner(enrollment, program_summary_schema, certificates=_NO_PREFETCH):
    """Dump shared by /check, /me, and the enroll/withdraw/progress
    responses — always the learner's own data, and the linked Program is
    dumped with the PUBLIC SUMMARY shape (no modules/curriculum) so an
    archived program's hidden curriculum is never leaked through this
    endpoint regardless of its current status (spec: "the enrollment
    should not leak hidden curriculum" through the account endpoint).

    `can_access_curriculum`/`access_reason` (spec section J) are the one
    learner-facing "why can't I see this" state, computed by
    app/services/learning_access.py's curriculum_access_state — My
    Learning uses this to distinguish "program exists" from "your Circle
    access is currently paused" without exposing any
    CircleSubscription id/provider/payment detail (none of which this
    function ever reads in the first place). `program_available` stays
    purely about program status, never overloaded to mean Circle
    entitlement.
    """
    program = enrollment.learning_program
    summary = progress_summary(enrollment, program)
    current_lesson_ids = set(_current_lesson_ids(program))
    can_access_curriculum, access_reason = curriculum_access_state(enrollment, enrollment.user)
    return {
        "id": enrollment.id,
        "status": enrollment.status,
        "enrolled_at": enrollment.enrolled_at.isoformat() if enrollment.enrolled_at else None,
        "withdrawn_at": enrollment.withdrawn_at.isoformat() if enrollment.withdrawn_at else None,
        "completed_at": enrollment.completed_at.isoformat() if enrollment.completed_at else None,
        "completed_lessons": summary["completed_lessons"],
        "total_lessons": summary["total_lessons"],
        "progress_percent": summary["progress_percent"],
        # Which of the program's CURRENT lessons this learner has marked
        # complete — small and the learner's own data, so safe to include
        # unconditionally; the curriculum UI needs this to render each
        # lesson's own Mark complete/Completed toggle correctly (the
        # aggregate count/percent above isn't enough for that).
        "completed_lesson_ids": sorted(p.lesson_id for p in enrollment.lesson_progress if p.lesson_id in current_lesson_ids),
        "program_available": open_to_enrolled(program),
        "can_access_curriculum": can_access_curriculum,
        "access_reason": access_reason,
        "program": program_summary_schema.dump(program),
        # Certificate-enabled program (eligible for WSF certificates) and the
        # learner's active certificate, if issued. `certificates` is an
        # optional {enrollment_id: certificate} prefetch for list pages.
        "certificate_enabled": program_issues_certificates(program),
        "next_lesson_id": next_lesson_id(program, [p.lesson_id for p in enrollment.lesson_progress]),
        # Resume point (only while that lesson is still part of the course).
        "last_lesson_id": enrollment.last_lesson_id if enrollment.last_lesson_id in current_lesson_ids else None,
        "last_lesson_title": enrollment.last_lesson.title
        if enrollment.last_lesson_id in current_lesson_ids and enrollment.last_lesson is not None else None,
        "last_accessed_at": enrollment.last_accessed_at.isoformat() if enrollment.last_accessed_at else None,
        "final_assessment": assessment_summary(program),
        "final_assessment_best_score": enrollment.final_assessment_best_score,
        "final_assessment_passed": enrollment.final_assessment_passed_at is not None,
        "final_assessment_attempts": attempt_count(enrollment) if program.final_assessment else 0,
        "certificate": _owner_certificate(enrollment, certificates),
        "certificate_pending_verification": _pending_verification(enrollment),
        # Phase 7: what completion needs (with what is still missing), and
        # which lessons sequential unlocking keeps closed for now.
        "completion_requirements": _requirements(enrollment, summary),
        "sequential_unlock": program.sequential_unlock or "off",
        "locked_lesson_ids": sorted(_locked(enrollment)),
    }


def _requirements(enrollment, summary):
    from app.services.learning_progression import requirement_status

    return requirement_status(enrollment, summary)


def _locked(enrollment):
    from app.services.learning_progression import locked_lessons

    return locked_lessons(enrollment).keys()


def _pending_verification(enrollment):
    from app.services.learning_certificates import certificate_pending_verification

    return certificate_pending_verification(enrollment)


def _owner_certificate(enrollment, certificates):
    from app.services.learning_certificates import active_certificate_for, owner_certificate_payload

    certificate = active_certificate_for(enrollment) if certificates is _NO_PREFETCH else certificates.get(enrollment.id)
    return owner_certificate_payload(certificate) if certificate is not None else None


def prefetch_active_certificates(enrollments):
    from app.models.learning_certificate import LearningCertificate

    ids = [e.id for e in enrollments]
    if not ids:
        return {}
    rows = LearningCertificate.query.filter(
        LearningCertificate.enrollment_id.in_(ids), LearningCertificate.status == "active"
    ).all()
    return {c.enrollment_id: c for c in rows}


# --- Phase 8: My Learning overview ------------------------------------------------------


def learning_overview(user):
    """For each of the learner's active enrollments: graded assessments not
    yet passed (or in progress), assignments still to submit or revise, and
    reviewer feedback. A fixed number of queries whatever the number of
    courses (curricula, attempts, open attempts and submissions are each
    loaded once)."""
    from sqlalchemy.orm import selectinload

    from app.models.learning import LearningModule
    from app.models.learning_assessment import LearningAssessmentSession
    from app.models.learning_assignment import LearningAssignmentSubmission as Sub
    from app.models.learning_enrollment import LearningAssessmentAttempt
    from app.services.learning_assignments import _state as assignment_state, lesson_assignments
    from app.services.learning_quizzes import learner_state, program_assessments

    enrollments = (LearningEnrollment.query
                   .options(selectinload(LearningEnrollment.learning_program)
                            .selectinload(LearningProgram.modules).selectinload(LearningModule.lessons))
                   .filter(LearningEnrollment.user_id == user.id, LearningEnrollment.status == "active").all())
    ids = [e.id for e in enrollments]
    if not ids:
        return {}
    attempts = LearningAssessmentAttempt.query.filter(LearningAssessmentAttempt.enrollment_id.in_(ids)).order_by(
        LearningAssessmentAttempt.submitted_at, LearningAssessmentAttempt.id).all()
    sessions = LearningAssessmentSession.query.filter(LearningAssessmentSession.enrollment_id.in_(ids),
                                                      LearningAssessmentSession.status == "open").all()
    submissions = Sub.query.filter(Sub.enrollment_id.in_(ids)).order_by(Sub.revision).all()

    def matches(row, a):
        if row.scope != a.scope:
            return False
        if a.scope == "lesson":
            return row.lesson_id == a.lesson.id and row.assessment_key == a.key
        if a.scope == "module":
            return row.module_id == a.module.id
        return True

    out = {}
    for enrollment in enrollments:
        program = enrollment.learning_program
        if not open_to_enrolled(program):
            continue
        mine_attempts = [a for a in attempts if a.enrollment_id == enrollment.id]
        mine_sessions = [x for x in sessions if x.enrollment_id == enrollment.id]
        pending_assessments = []
        for assessment in program_assessments(program):
            state = learner_state(enrollment, assessment, [a for a in mine_attempts if matches(a, assessment)],
                                  next((x for x in mine_sessions if matches(x, assessment)), None))
            if state["openSessionId"] or (not state["passed"] and state["canStart"]):
                item = {k: state[k] for k in ("scope", "lessonId", "moduleId", "title", "required", "attemptsUsed", "attemptsRemaining")}
                item["inProgress"] = bool(state["openSessionId"])
                pending_assessments.append(item)
        grouped = {}
        for row in submissions:
            if row.enrollment_id == enrollment.id:
                grouped.setdefault((row.lesson_id, row.assignment_key), []).append(row)
        pending_assignments, feedback = [], []
        for module in program.modules:
            for lesson in module.lessons:
                for block in lesson_assignments(lesson):
                    state = assignment_state(block, lesson, grouped.get((lesson.id, block["id"]), []))
                    if state["canEdit"] and not state["awaitingReview"]:
                        pending_assignments.append({k: state[k] for k in ("lessonId", "key", "title", "required", "status", "statusLabel")})
                    if state["feedback"]:
                        feedback.append({k: state[k] for k in ("lessonId", "key", "title", "feedback", "feedbackStatus", "reviewedAt")})
        feedback.sort(key=lambda f: f["reviewedAt"] or "", reverse=True)
        out[enrollment.id] = {"pendingAssessments": pending_assessments, "pendingAssignments": pending_assignments,
                              "feedback": feedback[:5]}
    return out
