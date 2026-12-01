"""First-party WSF learner enrollment for a `free`- or `circle_only`-
access LearningProgram (see app/services/learning_enrollments.py). An
`external` or `product` program never gets a row here — see that
module's own docstring for why.

One lifecycle row per (program, user): withdrawing and later
re-enrolling reactivates the SAME row rather than creating a new one, so
a learner's lesson progress is preserved across a withdrawal. Unlike
EventRegistration's three-state `status`, completion is NOT a stored
lifecycle status — it is represented by `completed_at != null` so an
enrollment is never in an ambiguous "active and completed" vs
"completed but somehow also withdrawn" double-state; the only stored
`status` values are `active`/`withdrawn`, and completion layers on top
of `active` via the timestamp alone.
"""
from app.extensions import db

LEARNING_ENROLLMENT_STATUSES = ("active", "withdrawn")
_LEARNING_ENROLLMENT_STATUS_CHECK_SQL = (
    "status IN (" + ", ".join(f"'{s}'" for s in LEARNING_ENROLLMENT_STATUSES) + ")"
)


class LearningEnrollment(db.Model):
    __tablename__ = "learning_enrollments"
    __table_args__ = (
        db.CheckConstraint(_LEARNING_ENROLLMENT_STATUS_CHECK_SQL, name="ck_learning_enrollments_status"),
        # One lifecycle row per (program, user) — see module docstring.
        db.UniqueConstraint("learning_program_id", "user_id", name="uq_learning_enrollments_program_user"),
        # "This user's enrollments" (GET /learning-enrollments/me, /check).
        db.Index("ix_learning_enrollments_user_status", "user_id", "status"),
        # "This program's learners" (admin enrollments list).
        db.Index("ix_learning_enrollments_program_status", "learning_program_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    learning_program_id = db.Column(
        db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="active")
    enrolled_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    withdrawn_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    # Optional final assessment (see app/services/learning_assessments.py):
    # the learner's best score (0-100) and when she first passed.
    final_assessment_best_score = db.Column(db.Integer, nullable=True)
    final_assessment_passed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    # Resume point: the lesson the learner last opened (never implies
    # completion). SET NULL if that lesson is later removed.
    last_lesson_id = db.Column(
        db.Integer, db.ForeignKey("learning_lessons.id", ondelete="SET NULL", name="fk_learning_enrollments_last_lesson_id"),
        nullable=True,
    )
    last_accessed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    # Learning expansion Phase 7: the completion rules this learner is held
    # to when a course's rules changed after she enrolled and Studio chose
    # to keep current learners on the earlier rules. NULL = follow the
    # course's current rules.
    completion_rules = db.Column(db.JSON, nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )

    learning_program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])
    user = db.relationship("User", foreign_keys=[user_id])
    last_lesson = db.relationship("LearningLesson", foreign_keys=[last_lesson_id])
    lesson_progress = db.relationship(
        "LearningLessonProgress", cascade="all, delete-orphan", backref="enrollment"
    )


class LearningLessonProgress(db.Model):
    """A row means "this lesson is currently marked complete" — presence
    alone is the signal (spec: "do not store duplicate booleans and
    completion rows"). Deleting the row (rather than storing a boolean
    `completed=False`) is how "mark incomplete" is represented.
    """

    __tablename__ = "learning_lesson_progress"
    __table_args__ = (
        # One completion row per (enrollment, lesson) — also the
        # idempotency/race-safety net behind POST .../complete.
        db.UniqueConstraint("enrollment_id", "lesson_id", name="uq_learning_lesson_progress_enrollment_lesson"),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(
        db.Integer, db.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lesson_id = db.Column(
        db.Integer, db.ForeignKey("learning_lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    completed_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    lesson = db.relationship("LearningLesson", foreign_keys=[lesson_id])


class LearningAssessmentAttempt(db.Model):
    """One graded final-assessment submission: score and outcome only (the
    learner's answers are never stored). Cascades only with its enrollment,
    so editing a course's questions never erases history."""

    __tablename__ = "learning_assessment_attempts"
    __table_args__ = (
        db.CheckConstraint("score BETWEEN 0 AND 100", name="ck_learning_assessment_attempts_score"),
        db.Index("ix_learning_assessment_attempts_enrollment", "enrollment_id"),
        db.Index("ix_learning_assessment_attempts_program_submitted", "learning_program_id", "submitted_at"),
        db.CheckConstraint("scope IN ('lesson', 'module', 'final')", name="ck_learning_assessment_attempts_scope"),
        db.Index("ix_learning_assessment_attempts_enrollment_scope", "enrollment_id", "scope"),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    passed = db.Column(db.Boolean, nullable=False)
    passing_score = db.Column(db.Integer, nullable=False)
    question_count = db.Column(db.Integer, nullable=False)
    submitted_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    # Learning expansion Phase 6: which assessment (existing rows: "final"),
    # the question-set version it was taken on, weighted points and
    # per-question right/wrong. Never the learner's answers.
    scope = db.Column(db.String(10), nullable=False, default="final", server_default="final")
    lesson_id = db.Column(db.Integer, db.ForeignKey("learning_lessons.id", ondelete="SET NULL",
                                                    name="fk_learning_assessment_attempts_lesson_id"), nullable=True)
    module_id = db.Column(db.Integer, db.ForeignKey("learning_modules.id", ondelete="SET NULL",
                                                    name="fk_learning_assessment_attempts_module_id"), nullable=True)
    assessment_key = db.Column(db.String(60), nullable=True)
    version_hash = db.Column(db.String(64), nullable=True)
    points_earned = db.Column(db.Integer, nullable=True)
    points_total = db.Column(db.Integer, nullable=True)
    results = db.Column(db.JSON, nullable=True)


class LearningMediaPosition(db.Model):
    """Learning expansion Phase 5: where a learner paused a PROTECTED audio
    block (the only player whose position WSF can read reliably; external
    players are never tracked). Saving a position never marks anything
    complete. Removed with its enrollment or lesson."""

    __tablename__ = "learning_media_positions"
    __table_args__ = (
        db.UniqueConstraint("enrollment_id", "lesson_id", "block_id", name="uq_learning_media_positions_block"),
        db.CheckConstraint("position_seconds >= 0", name="ck_learning_media_positions_position"),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey("learning_lessons.id", ondelete="CASCADE"), nullable=False)
    block_id = db.Column(db.String(40), nullable=False)
    position_seconds = db.Column(db.Integer, nullable=False, default=0)
    duration_seconds = db.Column(db.Integer, nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False)
