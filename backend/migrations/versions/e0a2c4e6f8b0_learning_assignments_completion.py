"""Learning expansion Phase 7: assignments, manual grading, completion
rules and optional sequential unlocking.

- learning_programs.completion_rules JSON NULL (NULL = the original rule:
  every lesson, plus the final assessment when it is required) and
  sequential_unlock VARCHAR(10) NOT NULL DEFAULT 'off' (+ CHECK), so every
  existing course keeps exactly its current behaviour.
- learning_enrollments.completion_rules JSON NULL: rules frozen for a
  learner who was already part-way when a course's rules changed.
- learning_assignment_submissions: text answers per revision, review
  status, feedback and reviewer (SET NULL).

Purely additive.

Downgrade drops all of it: every assignment answer, review and feedback is
lost, courses fall back to the original completion rule and to no
sequential unlocking. Completion dates and certificates already issued
are not touched.

Revision ID: e0a2c4e6f8b0
Revises: c6e8a0b2d4f6
"""
from alembic import op
import sqlalchemy as sa

revision = "e0a2c4e6f8b0"
down_revision = "c6e8a0b2d4f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_programs", sa.Column("completion_rules", sa.JSON(), nullable=True))
    op.add_column("learning_programs", sa.Column("sequential_unlock", sa.String(length=10), nullable=False, server_default="off"))
    op.create_check_constraint("ck_learning_programs_sequential_unlock", "learning_programs",
                               "sequential_unlock IN ('off', 'lessons', 'modules')")
    op.add_column("learning_enrollments", sa.Column("completion_rules", sa.JSON(), nullable=True))
    op.create_table(
        "learning_assignment_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), sa.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("learning_lessons.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assignment_key", sa.String(length=60), nullable=False),
        sa.Column("assignment_title", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'passed', 'needs_revision', 'not_passed')",
                           name="ck_learning_assignment_submissions_status"),
        sa.UniqueConstraint("enrollment_id", "lesson_id", "assignment_key", "revision",
                            name="uq_learning_assignment_submissions_revision"),
    )
    op.create_index("ix_learning_assignment_submissions_program_status", "learning_assignment_submissions",
                    ["learning_program_id", "status"])
    op.create_index("ix_learning_assignment_submissions_enrollment", "learning_assignment_submissions", ["enrollment_id"])


def downgrade():
    op.drop_index("ix_learning_assignment_submissions_enrollment", table_name="learning_assignment_submissions")
    op.drop_index("ix_learning_assignment_submissions_program_status", table_name="learning_assignment_submissions")
    op.drop_table("learning_assignment_submissions")
    op.drop_column("learning_enrollments", "completion_rules")
    op.drop_constraint("ck_learning_programs_sequential_unlock", "learning_programs", type_="check")
    op.drop_column("learning_programs", "sequential_unlock")
    op.drop_column("learning_programs", "completion_rules")
