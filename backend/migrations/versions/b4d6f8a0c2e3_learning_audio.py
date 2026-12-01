"""Learning expansion Phase 5: audio playback.

- learning_material_tokens.purpose VARCHAR(10) NOT NULL DEFAULT 'download'
  ("download" | "stream"). Existing tokens keep meaning "download".
- learning_media_positions: where a learner paused a protected audio block
  (enrollment, lesson, block id, seconds). Cascades with its enrollment and
  lesson; never implies completion.

Protected audio files reuse learning_materials (format MP3/M4A); no new
storage. Purely additive.

Downgrade drops the column and the table: saved listening positions are
lost, and outstanding (<= 30 minute) stream tokens become download tokens
that the older code never issues for audio, so they simply expire.

Revision ID: b4d6f8a0c2e3
Revises: a3c5e7f9b1d2
"""
from alembic import op
import sqlalchemy as sa

revision = "b4d6f8a0c2e3"
down_revision = "a3c5e7f9b1d2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_material_tokens",
                  sa.Column("purpose", sa.String(length=10), nullable=False, server_default="download"))
    op.create_table(
        "learning_media_positions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enrollment_id", sa.Integer(), sa.ForeignKey("learning_enrollments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("learning_lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", sa.String(length=40), nullable=False),
        sa.Column("position_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("enrollment_id", "lesson_id", "block_id", name="uq_learning_media_positions_block"),
        sa.CheckConstraint("position_seconds >= 0", name="ck_learning_media_positions_position"),
    )
    op.create_index("ix_learning_media_positions_enrollment_id", "learning_media_positions", ["enrollment_id"])


def downgrade():
    op.drop_index("ix_learning_media_positions_enrollment_id", table_name="learning_media_positions")
    op.drop_table("learning_media_positions")
    op.drop_column("learning_material_tokens", "purpose")
