"""Learning (Phase 4): keep every final-assessment attempt.

New table learning_assessment_attempts: one row per graded submission with
the score, pass/fail, the pass mark and question count in force at the
time. The learner's answers are NOT stored. Rows cascade only with their
enrollment (an enrollment is never deleted by curriculum or assessment
edits), so editing questions never erases history. Existing best scores and
pass times on learning_enrollments are untouched; earlier attempts were
never recorded and are not invented.

Downgrade drops the table (attempt history since the upgrade is lost; best
scores, passes and certificates remain).

Revision ID: e8f2b4d6a1c3
Revises: d7e1a9c3b5f2
"""
from alembic import op
import sqlalchemy as sa

revision = "e8f2b4d6a1c3"
down_revision = "d7e1a9c3b5f2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_assessment_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), sa.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("passing_score", sa.Integer(), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_learning_assessment_attempts_score"),
    )
    op.create_index("ix_learning_assessment_attempts_enrollment", "learning_assessment_attempts", ["enrollment_id"])
    op.create_index("ix_learning_assessment_attempts_program_submitted", "learning_assessment_attempts",
                    ["learning_program_id", "submitted_at"])


def downgrade():
    op.drop_index("ix_learning_assessment_attempts_program_submitted", table_name="learning_assessment_attempts")
    op.drop_index("ix_learning_assessment_attempts_enrollment", table_name="learning_assessment_attempts")
    op.drop_table("learning_assessment_attempts")
