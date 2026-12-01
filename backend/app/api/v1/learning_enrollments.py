"""Self-service Learning enrollment and lesson-progress tracking for any
active authenticated WSF account — free published LearningPrograms only
(see app/services/learning_enrollments.py for the eligibility rules and
why external/product programs are rejected here rather than silently
ignored). No Community-membership requirement, no new CMS permission.
"""
from flask import Blueprint, request
from sqlalchemy.exc import IntegrityError
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import active_user_required
from app.extensions import db, limiter
from app.models.learning import LearningLesson
from app.models.learning_enrollment import LearningEnrollment
from app.schemas.learning import LearningModuleSchema, learning_program_summary_schema
from app.services.learning_emails import safely, send_completion_once, send_enrollment_confirmation
from app.services.learning_enrollments import (
    enroll,
    fetch_program_or_404,
    fetch_protected_curriculum,
    mark_lesson_complete,
    mark_lesson_incomplete,
    prefetch_active_certificates,
    record_lesson_visit,
    serialize_enrollment_for_owner,
    submit_final_assessment,
    withdraw,
)
from app.services.learning_assessments import learner_assessment_payload
from app.services.learning_catalog import catalog_stats
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

learning_enrollments_bp = Blueprint("learning_enrollments", __name__)
api = Api(learning_enrollments_bp)

_program_summary_schema = learning_program_summary_schema()


def _dump_enrollment(enrollment):
    return serialize_enrollment_for_owner(enrollment, _program_summary_schema)


def _fetch_owned_enrollment_or_404(enrollment_id, user):
    enrollment = db.session.get(LearningEnrollment, enrollment_id)
    if enrollment is None or enrollment.user_id != user.id:
        raise ApiError("Enrollment not found.", 404, code="not_found")
    return enrollment


def _fetch_lesson_or_404(lesson_id):
    lesson = db.session.get(LearningLesson, lesson_id)
    if lesson is None:
        raise ApiError("Lesson not found.", 404, code="not_found")
    return lesson


def _send_enrollment_confirmation_email(user, program):
    # services/learning_emails.py: escaped, links to the course and My
    # Learning, logged (never raised) on delivery failure.
    safely(send_enrollment_confirmation, user, program)


class LearningEnrollmentListResource(Resource):
    decorators = [limiter.limit("30 per minute", methods=["POST"])]

    @active_user_required
    def post(self):
        data = request.get_json(silent=True) or {}
        program_id = data.get("program_id")
        if not isinstance(program_id, int) or isinstance(program_id, bool) or program_id <= 0:
            raise ApiError("program_id must be a positive integer.", 422, code="validation_error")

        program = fetch_program_or_404(program_id)
        enrollment, created = enroll(program, current_user)
        if created:
            _send_enrollment_confirmation_email(current_user, program)
        return success_response({"enrollment": _dump_enrollment(enrollment), "enrolled": True})


class LearningEnrollmentCheckResource(Resource):
    @active_user_required
    def get(self):
        program_id = request.args.get("program_id", type=int)
        if not program_id or program_id <= 0:
            return success_response({"enrolled": False, "enrollment": None})
        enrollment = LearningEnrollment.query.filter_by(
            learning_program_id=program_id, user_id=current_user.id
        ).first()
        if enrollment is None:
            return success_response({"enrolled": False, "enrollment": None})
        return success_response({"enrolled": enrollment.status == "active", "enrollment": _dump_enrollment(enrollment)})


class LearningOverviewResource(Resource):
    """Phase 8: pending assessments, pending assignments and feedback for
    every active course of the signed-in learner, in one request."""

    @active_user_required
    def get(self):
        from app.services.learning_enrollments import learning_overview

        payload, status = success_response({str(k): v for k, v in learning_overview(current_user).items()})
        return payload, status, {"Cache-Control": "private, no-store"}


class LearningEnrollmentMeResource(Resource):
    @active_user_required
    def get(self):
        query = LearningEnrollment.query.filter_by(user_id=current_user.id)

        state = request.args.get("state")
        if state == "current":
            query = query.filter(LearningEnrollment.status == "active", LearningEnrollment.completed_at.is_(None))
        elif state == "completed":
            query = query.filter(LearningEnrollment.status == "active", LearningEnrollment.completed_at.isnot(None))
        elif state == "withdrawn":
            query = query.filter(LearningEnrollment.status == "withdrawn")

        query = query.order_by(LearningEnrollment.enrolled_at.desc())
        result = paginate(query, schema=None)
        certificates = prefetch_active_certificates(result["items"])
        # Per-request schema: the batched stats must never outlive this request.
        program_schema = learning_program_summary_schema()
        program_schema.context = {"catalog_stats": catalog_stats([e.learning_program_id for e in result["items"]])}
        items = [serialize_enrollment_for_owner(e, program_schema, certificates) for e in result["items"]]
        return success_response(items, meta=result["meta"])


class LearningEnrollmentWithdrawResource(Resource):
    @active_user_required
    def post(self, enrollment_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        enrollment = withdraw(enrollment, current_user)
        return success_response({"enrollment": _dump_enrollment(enrollment)})


class LearningEnrollmentCurriculumResource(Resource):
    """The protected curriculum endpoint (spec section H) — the ONE place
    an enrolled learner's full curriculum (lesson content, external
    URLs, safe Article/Resource refs) is ever returned, and only after
    app/services/learning_enrollments.py's fetch_protected_curriculum
    confirms ownership + enrollment/program availability + program-
    content eligibility (free, or circle_only with current Circle
    access) via the one central app/services/learning_access.py rule.
    """

    @active_user_required
    def get(self, enrollment_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        program = fetch_protected_curriculum(enrollment)
        from app.services.learning_progression import apply_locks_to_modules

        modules = apply_locks_to_modules(enrollment, LearningModuleSchema(many=True).dump(program.modules))
        payload, status = success_response(modules)
        return payload, status, {"Cache-Control": "private, no-store", "Vary": "Authorization"}


class LearningLessonCompletionResource(Resource):
    @active_user_required
    def post(self, enrollment_id, lesson_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        lesson = _fetch_lesson_or_404(lesson_id)
        mark_lesson_complete(enrollment, lesson)
        safely(send_completion_once, enrollment)  # after the commit; once per enrollment
        return success_response({"enrollment": _dump_enrollment(enrollment)})

    @active_user_required
    def delete(self, enrollment_id, lesson_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        lesson = _fetch_lesson_or_404(lesson_id)
        mark_lesson_incomplete(enrollment, lesson)
        return success_response({"enrollment": _dump_enrollment(enrollment)})


class LearningLessonVisitResource(Resource):
    """POST: the learner opened this lesson (resume point only)."""

    decorators = [limiter.limit("120 per minute")]

    @active_user_required
    def post(self, enrollment_id, lesson_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        lesson = _fetch_lesson_or_404(lesson_id)
        record_lesson_visit(enrollment, lesson)
        return success_response({"lastLessonId": lesson.id})


class LearningMediaPositionResource(Resource):
    """Phase 5: resume points for PROTECTED audio blocks in one lesson of the
    learner's own enrollment. GET -> {blockId: seconds}; PUT one block's
    position. Never marks anything complete; external players are not
    tracked (their position can't be read reliably)."""

    decorators = [limiter.limit("240 per minute")]

    @active_user_required
    def get(self, enrollment_id, lesson_id):
        from app.models.learning_enrollment import LearningMediaPosition

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        _fetch_lesson_or_404(lesson_id)
        rows = LearningMediaPosition.query.filter_by(enrollment_id=enrollment.id, lesson_id=lesson_id).all()
        return success_response({r.block_id: r.position_seconds for r in rows})

    @active_user_required
    def put(self, enrollment_id, lesson_id):
        from app.models.learning_enrollment import LearningMediaPosition
        from app.services.learning_enrollments import _check_progress_allowed

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        lesson = _fetch_lesson_or_404(lesson_id)
        _check_progress_allowed(enrollment, lesson)
        data = request.get_json(silent=True) or {}
        block_id, position = data.get("blockId"), data.get("position")
        block_ids = {b.get("id") for b in lesson.content or [] if isinstance(b, dict) and b.get("type") == "audio"
                     and b.get("source") == "upload"}
        if block_id not in block_ids:
            raise ApiError("This lesson has no such audio.", 404, code="not_found")
        if not isinstance(position, (int, float)) or isinstance(position, bool) or not 0 <= position <= 24 * 3600:
            raise ApiError("position must be a number of seconds.", 422, code="validation_error")
        duration = data.get("duration")
        duration = int(duration) if isinstance(duration, (int, float)) and not isinstance(duration, bool) and 0 < duration <= 24 * 3600 else None
        row = LearningMediaPosition.query.filter_by(enrollment_id=enrollment.id, lesson_id=lesson.id, block_id=block_id).first()
        if row is None:
            row = LearningMediaPosition(enrollment_id=enrollment.id, lesson_id=lesson.id, block_id=block_id)
            db.session.add(row)
        row.position_seconds = int(position)
        row.duration_seconds = duration
        try:
            db.session.commit()
        except IntegrityError:  # two first saves raced; keep the latest value
            db.session.rollback()
            LearningMediaPosition.query.filter_by(enrollment_id=enrollment.id, lesson_id=lesson.id, block_id=block_id) \
                .update({"position_seconds": int(position), "duration_seconds": duration})
            db.session.commit()
        return success_response({"blockId": block_id, "position": int(position)})


class LearningFinalAssessmentResource(Resource):
    """The optional final assessment of the learner's own enrollment:
    GET the questions (never the answers), POST answers to be graded.
    Submissions are rate limited: each reveals right/wrong per question, so
    unlimited rapid retries would let answers be mined by trial."""

    decorators = [limiter.limit("20 per hour", methods=["POST"])]

    @active_user_required
    def get(self, enrollment_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        fetch_protected_curriculum(enrollment)
        return success_response(learner_assessment_payload(enrollment))

    @active_user_required
    def post(self, enrollment_id):
        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        data = request.get_json(silent=True) or {}
        result = submit_final_assessment(enrollment, data.get("answers"))
        safely(send_completion_once, enrollment)  # after the commit; once per enrollment
        return success_response({"result": result, "enrollment": _dump_enrollment(enrollment)})


def _assessment_ident(data):
    def as_int(value):
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    return {"scope": data.get("scope"), "lesson_id": as_int(data.get("lessonId")), "module_id": as_int(data.get("moduleId")),
            "key": data.get("key") if isinstance(data.get("key"), str) else None}


class LearningAssessmentListResource(Resource):
    """Phase 6: every graded assessment of the course and where the learner stands."""

    @active_user_required
    def get(self, enrollment_id):
        from app.services.learning_enrollments import assessment_states

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        fetch_protected_curriculum(enrollment)
        return success_response(assessment_states(enrollment))


class LearningAssessmentSessionListResource(Resource):
    """Start (or resume) an attempt. Rate limited like submissions."""

    decorators = [limiter.limit("30 per hour")]

    @active_user_required
    def post(self, enrollment_id):
        from app.services.learning_enrollments import start_assessment

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        return success_response(start_assessment(enrollment, **_assessment_ident(request.get_json(silent=True) or {})), status=201)


class LearningAssessmentSessionResource(Resource):
    """Autosave the learner's answers in an open attempt."""

    decorators = [limiter.limit("240 per hour")]

    @active_user_required
    def put(self, enrollment_id, session_id):
        from app.services.learning_enrollments import save_assessment_answers

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        data = request.get_json(silent=True) or {}
        return success_response(save_assessment_answers(enrollment, session_id, data.get("answers")))


class LearningAssessmentSubmitResource(Resource):
    decorators = [limiter.limit("20 per hour")]

    @active_user_required
    def post(self, enrollment_id, session_id):
        from app.services.learning_enrollments import submit_assessment

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        data = request.get_json(silent=True) or {}
        result = submit_assessment(enrollment, session_id, data.get("answers") if isinstance(data.get("answers"), dict) else {})
        safely(send_completion_once, enrollment)
        return success_response({"result": result, "enrollment": _dump_enrollment(enrollment)})


class LearningAssessmentHistoryResource(Resource):
    @active_user_required
    def get(self, enrollment_id):
        from app.services.learning_enrollments import assessment_history

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        args = request.args
        # The web client sends query parameters in snake_case (its request
        # interceptor converts them); accept both spellings.
        lesson_id = args.get("lessonId", type=int) or args.get("lesson_id", type=int)
        module_id = args.get("moduleId", type=int) or args.get("module_id", type=int)
        ident = _assessment_ident({"scope": args.get("scope"), "key": args.get("key"), "lessonId": lesson_id, "moduleId": module_id})
        return success_response(assessment_history(enrollment, **ident))


class LearningAssignmentListResource(Resource):
    """Phase 7: every assignment of the course and where the learner stands."""

    @active_user_required
    def get(self, enrollment_id):
        from app.services.learning_assignments import assignment_states

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        fetch_protected_curriculum(enrollment)
        return success_response(assignment_states(enrollment))


class LearningAssignmentResource(Resource):
    """Phase 7: the learner's own answer to one assignment. GET it, PUT a
    draft, POST .../submit to send it for review. Staff review it in Studio."""

    decorators = [limiter.limit("120 per hour", methods=["PUT"])]

    def _context(self, enrollment_id, lesson_id, key):
        from app.services.learning_assignments import find_assignment
        from app.services.learning_enrollments import _check_progress_allowed

        enrollment = _fetch_owned_enrollment_or_404(enrollment_id, current_user)
        fetch_protected_curriculum(enrollment)
        lesson = _fetch_lesson_or_404(lesson_id)
        _check_progress_allowed(enrollment, lesson)
        find_assignment(lesson, key)
        return enrollment, lesson

    @active_user_required
    def get(self, enrollment_id, lesson_id, key):
        from app.services.learning_assignments import learner_view

        enrollment, lesson = self._context(enrollment_id, lesson_id, key)
        payload, status = success_response(learner_view(enrollment, lesson, key))
        return payload, status, {"Cache-Control": "private, no-store"}

    @active_user_required
    def put(self, enrollment_id, lesson_id, key):
        from app.services.learning_assignments import save_draft

        enrollment, lesson = self._context(enrollment_id, lesson_id, key)
        return success_response(save_draft(enrollment, lesson, key, (request.get_json(silent=True) or {}).get("body")))


class LearningAssignmentSubmitResource(LearningAssignmentResource):
    decorators = [limiter.limit("30 per hour")]

    @active_user_required
    def post(self, enrollment_id, lesson_id, key):
        from app.services.learning_assignments import learner_view, submit
        from app.services.learning_enrollments import _apply_completion, progress_summary

        enrollment, lesson = self._context(enrollment_id, lesson_id, key)
        submit(enrollment, lesson, key, (request.get_json(silent=True) or {}).get("body"))
        _apply_completion(enrollment, progress_summary(enrollment))  # "submitted" may be all a course requires
        db.session.commit()
        safely(send_completion_once, enrollment)
        return success_response({"assignment": learner_view(enrollment, lesson, key), "enrollment": _dump_enrollment(enrollment)})


api.add_resource(LearningEnrollmentListResource, "")
api.add_resource(LearningEnrollmentCheckResource, "/check")
api.add_resource(LearningEnrollmentMeResource, "/me")
api.add_resource(LearningOverviewResource, "/me/overview")
api.add_resource(LearningEnrollmentWithdrawResource, "/<int:enrollment_id>/withdraw")
api.add_resource(LearningEnrollmentCurriculumResource, "/<int:enrollment_id>/curriculum")
api.add_resource(LearningLessonVisitResource, "/<int:enrollment_id>/lessons/<int:lesson_id>/visit")
api.add_resource(LearningMediaPositionResource, "/<int:enrollment_id>/lessons/<int:lesson_id>/media-positions")
api.add_resource(LearningLessonCompletionResource, "/<int:enrollment_id>/lessons/<int:lesson_id>/complete")
api.add_resource(LearningFinalAssessmentResource, "/<int:enrollment_id>/assessment")
api.add_resource(LearningAssessmentListResource, "/<int:enrollment_id>/assessments")
api.add_resource(LearningAssessmentSessionListResource, "/<int:enrollment_id>/assessments/sessions")
api.add_resource(LearningAssessmentSessionResource, "/<int:enrollment_id>/assessments/sessions/<int:session_id>")
api.add_resource(LearningAssessmentSubmitResource, "/<int:enrollment_id>/assessments/sessions/<int:session_id>/submit")
api.add_resource(LearningAssessmentHistoryResource, "/<int:enrollment_id>/assessments/history")
api.add_resource(LearningAssignmentListResource, "/<int:enrollment_id>/assignments")
api.add_resource(LearningAssignmentResource, "/<int:enrollment_id>/lessons/<int:lesson_id>/assignments/<string:key>")
api.add_resource(LearningAssignmentSubmitResource, "/<int:enrollment_id>/lessons/<int:lesson_id>/assignments/<string:key>/submit")
