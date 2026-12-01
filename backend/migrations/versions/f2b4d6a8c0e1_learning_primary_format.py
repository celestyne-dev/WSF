"""Learning expansion Phase 2: descriptive primary learning format.

- learning_programs.primary_format VARCHAR(10) NULL, with a CHECK for
  text | video | audio | mixed | external.

NULL means "automatic": the label and filter keep using the format derived
from lesson types, so EVERY existing course is unchanged (no backfill).
"audio" is allowed by the constraint but not accepted by the API until audio
playback exists. Studio defaults new courses to "mixed".

Downgrade drops the column: formats chosen after the upgrade are lost and
those courses fall back to the derived label (no other data is touched).

Revision ID: f2b4d6a8c0e1
Revises: e8f2b4d6a1c3
"""
from alembic import op
import sqlalchemy as sa

revision = "f2b4d6a8c0e1"
down_revision = "e8f2b4d6a1c3"
branch_labels = None
depends_on = None

CHECK = "primary_format IS NULL OR primary_format IN ('text', 'video', 'audio', 'mixed', 'external')"


def upgrade():
    op.add_column("learning_programs", sa.Column("primary_format", sa.String(length=10), nullable=True))
    op.create_check_constraint("ck_learning_programs_primary_format", "learning_programs", CHECK)


def downgrade():
    op.drop_constraint("ck_learning_programs_primary_format", "learning_programs", type_="check")
    op.drop_column("learning_programs", "primary_format")
