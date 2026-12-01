"""Learning expansion Phase 6: lesson quizzes, module assessments and
attempt rules on one assessment engine.

- learning_modules.assessment JSON NULL (a module assessment definition).
- learning_programs.final_assessment_settings JSON NULL (title,
  instructions, attempts, score policy, shuffling, time limit, feedback for
  the existing final assessment). NULL = the pre-Phase 6 behaviour.
- learning_assessment_attempts gains scope (NOT NULL DEFAULT 'final', so
  every existing row stays a final-assessment attempt), lesson_id and
  module_id (SET NULL), assessment_key, version_hash, points_earned,
  points_total and results (per-question right/wrong; never answers).
- learning_assessment_sessions: attempts in progress (order, deadline,
  autosaved answers).
- learning_assessment_versions: each question set an attempt was taken on.

Purely additive; no existing value changes.

Downgrade drops all of the above: lesson-quiz and module-assessment
definitions and their attempts' context are lost (those attempt ROWS
remain and would be read by older code as final-assessment attempts, so the
downgrade deletes attempts whose scope is not 'final' first), open
attempts and saved answers are lost, and final-assessment settings revert
to unlimited retakes / best score.

Revision ID: c6e8a0b2d4f6
Revises: b4d6f8a0c2e3
"""
from alembic import op
import sqlalchemy as sa

revision = "c6e8a0b2d4f6"
down_revision = "b4d6f8a0c2e3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_modules", sa.Column("assessment", sa.JSON(), nullable=True))
    op.add_column("learning_programs", sa.Column("final_assessment_settings", sa.JSON(), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("scope", sa.String(length=10), nullable=False, server_default="final"))
    op.add_column("learning_assessment_attempts", sa.Column("lesson_id", sa.Integer(), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("module_id", sa.Integer(), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("assessment_key", sa.String(length=60), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("version_hash", sa.String(length=64), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("points_earned", sa.Integer(), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("points_total", sa.Integer(), nullable=True))
    op.add_column("learning_assessment_attempts", sa.Column("results", sa.JSON(), nullable=True))
    op.create_foreign_key("fk_learning_assessment_attempts_lesson_id", "learning_assessment_attempts", "learning_lessons",
                          ["lesson_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_learning_assessment_attempts_module_id", "learning_assessment_attempts", "learning_modules",
                          ["module_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint("ck_learning_assessment_attempts_scope", "learning_assessment_attempts",
                               "scope IN ('lesson', 'module', 'final')")
    op.create_index("ix_learning_assessment_attempts_enrollment_scope", "learning_assessment_attempts", ["enrollment_id", "scope"])
    op.create_table(
        "learning_assessment_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), sa.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("learning_lessons.id", ondelete="SET NULL"), nullable=True),
        sa.Column("module_id", sa.Integer(), sa.ForeignKey("learning_modules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assessment_key", sa.String(length=60), nullable=False),
        sa.Column("version_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("question_order", sa.JSON(), nullable=False),
        sa.Column("option_order", sa.JSON(), nullable=True),
        sa.Column("draft_answers", sa.JSON(), nullable=True),
        sa.CheckConstraint("status IN ('open', 'submitted', 'expired', 'abandoned')", name="ck_learning_assessment_sessions_status"),
        sa.CheckConstraint("scope IN ('lesson', 'module', 'final')", name="ck_learning_assessment_sessions_scope"),
    )
    op.create_index("ix_learning_assessment_sessions_enrollment_status", "learning_assessment_sessions", ["enrollment_id", "status"])
    op.create_table(
        "learning_assessment_versions",
        sa.Column("version_hash", sa.String(length=64), primary_key=True),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table("learning_assessment_versions")
    op.drop_index("ix_learning_assessment_sessions_enrollment_status", table_name="learning_assessment_sessions")
    op.drop_table("learning_assessment_sessions")
    # Older code would read quiz/module attempts as final-assessment attempts.
    op.execute("DELETE FROM learning_assessment_attempts WHERE scope <> 'final'")
    op.drop_index("ix_learning_assessment_attempts_enrollment_scope", table_name="learning_assessment_attempts")
    op.drop_constraint("ck_learning_assessment_attempts_scope", "learning_assessment_attempts", type_="check")
    op.drop_constraint("fk_learning_assessment_attempts_module_id", "learning_assessment_attempts", type_="foreignkey")
    op.drop_constraint("fk_learning_assessment_attempts_lesson_id", "learning_assessment_attempts", type_="foreignkey")
    for column in ("results", "points_total", "points_earned", "version_hash", "assessment_key", "module_id", "lesson_id", "scope"):
        op.drop_column("learning_assessment_attempts", column)
    op.drop_column("learning_programs", "final_assessment_settings")
    op.drop_column("learning_modules", "assessment")
