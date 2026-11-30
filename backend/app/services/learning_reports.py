"""First-party learning statistics for Studio (Learning Phase 8).

Computed from WSF's own learning records (enrollments, lesson progress,
assessment attempts, certificates), never from the consent-gated analytics
events and never sent anywhere. Every figure is an aggregate query; there is
no per-learner data in the report.

Definitions (also shown in Studio):
- enrollment: one learning_enrollments row. A learner has at most one per
  course (unique constraint), and re-enrolling reactivates the same row, so
  nothing is double-counted. Withdrawn enrollments still count as enrollments.
- new enrollments: rows whose enrolled_at falls in the period.
- course started: an enrollment with at least one completed lesson.
- completion: an enrollment with completed_at set. Completion rate =
  completions / enrollments (all time, withdrawn included).
- active learners: distinct learners who, in the period, completed a lesson,
  opened a lesson (resume point) or submitted the final assessment.
- assessment attempts / pass rate: graded final-assessment submissions in
  the period and the share that passed. Attempts are recorded from Phase 4
  onwards.
- certificates issued: active certificates issued in the period (all time
  in totals); revoked ones are reported separately.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, distinct, func

from app.extensions import db

MAX_DAYS = 366


def _rate(numerator, denominator):
    return round(100 * numerator / denominator, 1) if denominator else None


def learning_report(days=30, now=None):
    from app.models.learning import LearningProgram
    from app.models.learning_certificate import LearningCertificate
    from app.models.learning_enrollment import LearningAssessmentAttempt, LearningEnrollment, LearningLessonProgress

    days = max(1, min(int(days), MAX_DAYS))
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    E = LearningEnrollment

    started_ids = db.session.query(LearningLessonProgress.enrollment_id).distinct().subquery()
    total, completed, withdrawn, started = db.session.query(
        func.count(E.id),
        func.count(E.completed_at),
        func.sum(case((E.status == "withdrawn", 1), else_=0)),
        func.sum(case((E.id.in_(db.session.query(started_ids.c.enrollment_id)), 1), else_=0)),
    ).one()
    total, completed, withdrawn, started = total or 0, completed or 0, int(withdrawn or 0), int(started or 0)

    new_enrollments = E.query.filter(E.enrolled_at >= since).count()
    completions_in_period = E.query.filter(E.completed_at >= since).count()

    lesson_users = db.session.query(E.user_id).join(LearningLessonProgress, LearningLessonProgress.enrollment_id == E.id) \
        .filter(LearningLessonProgress.completed_at >= since)
    visit_users = db.session.query(E.user_id).filter(E.last_accessed_at >= since)
    attempt_users = db.session.query(E.user_id).join(LearningAssessmentAttempt, LearningAssessmentAttempt.enrollment_id == E.id) \
        .filter(LearningAssessmentAttempt.submitted_at >= since)
    active = lesson_users.union(visit_users, attempt_users).subquery()
    active_learners = db.session.query(func.count(distinct(active.c[0]))).scalar() or 0

    attempts, passed_attempts = db.session.query(
        func.count(LearningAssessmentAttempt.id), func.sum(case((LearningAssessmentAttempt.passed.is_(True), 1), else_=0)),
    ).filter(LearningAssessmentAttempt.submitted_at >= since).one()
    attempts, passed_attempts = attempts or 0, int(passed_attempts or 0)

    C = LearningCertificate
    certificates_total = C.query.filter(C.status == "active").count()
    certificates_in_period = C.query.filter(C.status == "active", C.issued_at >= since).count()
    certificates_revoked = C.query.filter(C.status == "revoked").count()

    # New enrollments per ISO week (Monday start) across the period.
    week = func.date_trunc("week", E.enrolled_at)
    trend = [
        {"weekStart": w.date().isoformat(), "enrollments": n}
        for w, n in db.session.query(week, func.count(E.id)).filter(E.enrolled_at >= since).group_by(week).order_by(week).all()
    ]

    # Free (public / registration required) vs premium (product) vs Circle.
    P = LearningProgram
    segment = case(
        (P.access_type == "free", case((P.registration_required.is_(True), "free_registration"), else_="free_public")),
        else_=P.access_type,
    )
    by_access = {seg: n for seg, n in db.session.query(segment, func.count(E.id)).join(P, P.id == E.learning_program_id).group_by(segment).all()}

    popular = [
        {"id": pid, "title": title, "slug": slug, "accessType": access, "enrollments": n, "completions": c,
         "completionRate": _rate(c, n)}
        for pid, title, slug, access, n, c in db.session.query(
            P.id, P.title, P.slug, P.access_type, func.count(E.id), func.count(E.completed_at),
        ).join(E, E.learning_program_id == P.id).group_by(P.id).order_by(func.count(E.id).desc(), P.title).limit(10).all()
    ]

    return {
        "periodDays": days,
        "since": since.isoformat(),
        "totals": {
            "enrollments": total,
            "coursesStarted": started,
            "completions": completed,
            "completionRate": _rate(completed, total),
            "withdrawn": withdrawn,
            "certificatesIssued": certificates_total,
            "certificatesRevoked": certificates_revoked,
        },
        "period": {
            "newEnrollments": new_enrollments,
            "completions": completions_in_period,
            "activeLearners": active_learners,
            "assessmentAttempts": attempts,
            "assessmentPassRate": _rate(passed_attempts, attempts),
            "certificatesIssued": certificates_in_period,
        },
        "enrollmentsByAccess": {k: by_access.get(k, 0) for k in ("free_public", "free_registration", "product", "circle_only", "external")},
        "weeklyNewEnrollments": trend,
        "popularCourses": popular,
    }
