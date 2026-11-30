"""Learning access (Phase 2): registration-required free courses and free
preview lessons.

- learning_programs.registration_required BOOLEAN NOT NULL
    Every EXISTING row gets false, so every existing free course stays
    public exactly as before. The column's server default then becomes
    true, so courses created afterwards (including by raw SQL) default to
    "free with a free account". Only meaningful for access_type = 'free'.
- learning_lessons.is_preview BOOLEAN NOT NULL DEFAULT false
    No existing lesson becomes a preview; an editor opts each one in.

Additive only. Downgrade drops both columns: the registration choice and
preview flags editors set after the upgrade are lost (courses become
public again, matching the pre-upgrade behaviour); nothing else changes.

Revision ID: c4a8e2d6f1b3
Revises: b7e3f1a5c9d2
"""
from alembic import op
import sqlalchemy as sa

revision = "c4a8e2d6f1b3"
down_revision = "b7e3f1a5c9d2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_programs", sa.Column("registration_required", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column("learning_programs", "registration_required", existing_type=sa.Boolean(), existing_nullable=False,
                    server_default=sa.true())
    op.add_column("learning_lessons", sa.Column("is_preview", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("learning_lessons", "is_preview")
    op.drop_column("learning_programs", "registration_required")
