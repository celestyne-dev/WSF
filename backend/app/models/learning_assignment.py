"""Learning expansion Phase 7: assignment submissions.

One row per REVISION of a learner's answer to one `assignment` block of a
lesson. The newest revision is the current one: "draft" while the learner
writes (saved explicitly, never sent for review), "submitted" once she
presses Submit, then "passed", "needs_revision" or "not_passed" after an
authorised staff member reviews it with optional feedback. A resubmission
(when the assignment allows it) is a new revision, so earlier answers and
feedback are kept.

Only the learner (through her own enrollment) and staff with
learning.manage can read a submission. Deleted with the enrollment (and so
with the account); the reviewer link is cleared if the staff account goes.
Private reflections are a different thing: they never leave the learner's
device unless she pastes them into an assignment herself.
"""
from app.extensions import db

SUBMISSION_STATUSES = ("draft", "submitted", "passed", "needs_revision", "not_passed")
REVIEW_DECISIONS = ("passed", "needs_revision", "not_passed")


class LearningAssignmentSubmission(db.Model):
    __tablename__ = "learning_assignment_submissions"
    __table_args__ = (
        db.CheckConstraint("status IN ('draft', 'submitted', 'passed', 'needs_revision', 'not_passed')",
                           name="ck_learning_assignment_submissions_status"),
        db.UniqueConstraint("enrollment_id", "lesson_id", "assignment_key", "revision",
                            name="uq_learning_assignment_submissions_revision"),
        db.Index("ix_learning_assignment_submissions_program_status", "learning_program_id", "status"),
        db.Index("ix_learning_assignment_submissions_enrollment", "enrollment_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("learning_lessons.id", ondelete="SET NULL"), nullable=True)
    assignment_key = db.Column(db.String(60), nullable=False)
    assignment_title = db.Column(db.String(160), nullable=False, default="")
    revision = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(16), nullable=False, default="draft")
    body = db.Column(db.Text, nullable=False, default="")
    word_count = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    feedback = db.Column(db.Text, nullable=True)

    enrollment = db.relationship("LearningEnrollment", foreign_keys=[enrollment_id])
    lesson = db.relationship("LearningLesson", foreign_keys=[lesson_id])
    reviewer = db.relationship("User", foreign_keys=[reviewer_id])
