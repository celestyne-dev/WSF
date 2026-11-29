"""Story submission rights (Phase 5): permission to edit, permission to
publish, attribution preference, and the Terms/Privacy versions in force.
Existing submissions keep NULL ("not recorded"); nothing is backfilled.
Also adds the optional, editor-written topics.disclaimer (NULL = none).

Revision ID: c1f7a9d3e5b8
Revises: b9e5c3a7d1f4
"""
from alembic import op
import sqlalchemy as sa

revision = "c1f7a9d3e5b8"
down_revision = "b9e5c3a7d1f4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("story_submissions", sa.Column("consent_edit_given", sa.Boolean(), nullable=True))
    op.add_column("story_submissions", sa.Column("consent_publish_given", sa.Boolean(), nullable=True))
    op.add_column("story_submissions", sa.Column("attribution_preference", sa.String(20), nullable=True))
    op.add_column("story_submissions", sa.Column("terms_version_accepted", sa.String(120), nullable=True))
    op.add_column("story_submissions", sa.Column("privacy_version_accepted", sa.String(120), nullable=True))
    op.create_check_constraint(
        "ck_story_submissions_attribution_preference", "story_submissions",
        "attribution_preference IS NULL OR attribution_preference IN ('full_name', 'first_name', 'anonymous')")
    op.add_column("topics", sa.Column("disclaimer", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("topics", "disclaimer")
    op.drop_constraint("ck_story_submissions_attribution_preference", "story_submissions", type_="check")
    for column in ("privacy_version_accepted", "terms_version_accepted", "attribution_preference",
                   "consent_publish_given", "consent_edit_given"):
        op.drop_column("story_submissions", column)
