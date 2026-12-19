"""AdSense Phase 3: per-article advertising exclusion.

Adds articles.ads_excluded (boolean, NOT NULL, default false). An editor
can tick "No advertising on this story" in Studio; the advertising
eligibility rule (app/services/ad_eligibility.py) then never allows ads on
that article. Purely additive: every existing article keeps the default
(false), no other row or column changes, and nothing is advertised while
advertising stays switched off in Studio.

Downgrade drops the column (only editor choices recorded after upgrade are
lost; they are also in the audit log).

Revision ID: e2a4c6e8f0b1
Revises: d6b3d5f7a9c1
"""
from alembic import op
import sqlalchemy as sa

revision = "e2a4c6e8f0b1"
down_revision = "d6b3d5f7a9c1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("articles", schema=None) as batch_op:
        batch_op.add_column(sa.Column("ads_excluded", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table("articles", schema=None) as batch_op:
        batch_op.drop_column("ads_excluded")
