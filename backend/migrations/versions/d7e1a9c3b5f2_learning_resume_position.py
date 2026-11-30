"""Learning (Phase 3): remember where each learner left off.

- learning_enrollments.last_lesson_id -> learning_lessons.id, ON DELETE SET
  NULL (removing a lesson never removes an enrollment)
- learning_enrollments.last_accessed_at timestamptz

Both nullable and empty for existing enrollments (nothing is invented).
Opening a lesson records the position only; it never marks anything
complete. Downgrade drops the two columns (the resume point is lost;
progress, scores and certificates are untouched).

Revision ID: d7e1a9c3b5f2
Revises: c4a8e2d6f1b3
"""
from alembic import op
import sqlalchemy as sa

revision = "d7e1a9c3b5f2"
down_revision = "c4a8e2d6f1b3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_enrollments", sa.Column("last_lesson_id", sa.Integer(), nullable=True))
    op.add_column("learning_enrollments", sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_learning_enrollments_last_lesson_id", "learning_enrollments", "learning_lessons",
                          ["last_lesson_id"], ["id"], ondelete="SET NULL")


def downgrade():
    op.drop_constraint("fk_learning_enrollments_last_lesson_id", "learning_enrollments", type_="foreignkey")
    op.drop_column("learning_enrollments", "last_accessed_at")
    op.drop_column("learning_enrollments", "last_lesson_id")
