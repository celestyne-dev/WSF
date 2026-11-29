"""Women Who Shaped History (Phase 4): article metadata columns and the
`women_history` homepage module type. Configuration lives in SiteSetting
`women_history` (created on first save; the section stays hidden until an
editor turns it on). No content is created.

Revision ID: b9e5c3a7d1f4
Revises: a8d4b2f6c0e3
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b9e5c3a7d1f4"
down_revision = "a8d4b2f6c0e3"
branch_labels = None
depends_on = None

PATH_SLUG = "women-who-shaped-history"
# Homepage module types before this revision (frozen here, never imported
# from app code, so this migration stays reproducible).
PREVIOUS_TYPES = ['hero', 'featured_stories', 'latest_stories', 'featured_woman', 'series_feature', 'topic_collection', 'opportunities', 'jobs', 'events', 'resources', 'newsletter', 'partners', 'community_cta', 'mentorship_cta', 'editorial_callout', 'sponsor_placement', 'career_pathways', 'content_collection', 'career_moves', 'right_now', 'expert_guidance', 'community_stories', 'handpicked', 'people_spotlight', 'learning', 'mission']


def _module_types(extra):
    types = PREVIOUS_TYPES + (["women_history"] if extra else [])
    return "type IN (" + ", ".join(f"'{t}'" for t in types) + ")"


def upgrade():
    bind = op.get_bind()
    # The new public route reserves its slug: stop (before changing anything)
    # if an article, page or redirect already uses it, rather than hide it.
    for table, column in (("articles", "slug"), ("pages", "slug"), ("redirects", "from_slug")):
        hit = bind.execute(sa.text(f"SELECT 1 FROM {table} WHERE {column} = :s LIMIT 1"), {"s": PATH_SLUG}).first()
        if hit:
            raise RuntimeError(f'"{PATH_SLUG}" is already used in {table}.{column}; rename it before upgrading.')
    op.add_column("articles", sa.Column("history_section", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_articles_history_section", "articles", ["history_section"])
    for column in ("history_period_slugs", "history_collection_slugs", "impact_area_slugs"):
        op.add_column("articles", sa.Column(column, JSONB(), nullable=False, server_default="[]"))
    op.drop_constraint("ck_homepage_modules_type", "homepage_modules", type_="check")
    op.create_check_constraint("ck_homepage_modules_type", "homepage_modules", _module_types(True))


def downgrade():
    op.execute("DELETE FROM homepage_modules WHERE type = 'women_history'")
    op.drop_constraint("ck_homepage_modules_type", "homepage_modules", type_="check")
    op.create_check_constraint("ck_homepage_modules_type", "homepage_modules", _module_types(False))
    for column in ("impact_area_slugs", "history_collection_slugs", "history_period_slugs"):
        op.drop_column("articles", column)
    op.drop_index("ix_articles_history_section", table_name="articles")
    op.drop_column("articles", "history_section")
