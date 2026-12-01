"""Learning expansion Phase 6: assessment sessions and question versions.

LearningAssessmentSession is one attempt in progress (see
app/services/learning_quizzes.py): the server-chosen question/option order,
the deadline when there is a time limit, and the learner's autosaved
answers. Submitting turns it into exactly one LearningAssessmentAttempt
(score and outcome only) and clears the saved answers.

LearningAssessmentVersion keeps each distinct question set an attempt was
taken on (keyed by its hash), so historical results keep their meaning when
an editor later changes a question.
"""
from app.extensions import db

SESSION_STATUSES = ("open", "submitted", "expired", "abandoned")


class LearningAssessmentSession(db.Model):
    __tablename__ = "learning_assessment_sessions"
    __table_args__ = (
        db.CheckConstraint("status IN ('open', 'submitted', 'expired', 'abandoned')", name="ck_learning_assessment_sessions_status"),
        db.CheckConstraint("scope IN ('lesson', 'module', 'final')", name="ck_learning_assessment_sessions_scope"),
        db.Index("ix_learning_assessment_sessions_enrollment_status", "enrollment_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False)
    scope = db.Column(db.String(10), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("learning_lessons.id", ondelete="SET NULL"), nullable=True)
    module_id = db.Column(db.Integer, db.ForeignKey("learning_modules.id", ondelete="SET NULL"), nullable=True)
    assessment_key = db.Column(db.String(60), nullable=False)
    version_hash = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(12), nullable=False, default="open")
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    question_order = db.Column(db.JSON, nullable=False)
    option_order = db.Column(db.JSON, nullable=True)
    draft_answers = db.Column(db.JSON, nullable=True)


class LearningAssessmentVersion(db.Model):
    __tablename__ = "learning_assessment_versions"

    version_hash = db.Column(db.String(64), primary_key=True)
    questions = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
