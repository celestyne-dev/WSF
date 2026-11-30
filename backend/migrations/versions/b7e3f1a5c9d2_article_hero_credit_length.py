"""Image credits and captions: widen to fit full attributions and align
the article copy with the media library it is copied from.
- articles.hero_image_credit  varchar(200) -> varchar(2000)
- media.credit                varchar(255) -> varchar(2000)
- articles.hero_image_caption varchar(400) -> varchar(500) (= media.caption)
Widening only: every existing credit and caption is kept exactly as it is.

Revision ID: b7e3f1a5c9d2
Revises: a6d2e0f4b8c5
"""
from alembic import op
import sqlalchemy as sa

revision = "b7e3f1a5c9d2"
down_revision = "a6d2e0f4b8c5"
branch_labels = None
depends_on = None


CHANGES = (("articles", "hero_image_credit", 200, 2000), ("media", "credit", 255, 2000),
           ("articles", "hero_image_caption", 400, 500))


def upgrade():
    for table, column, old, new in CHANGES:
        op.alter_column(table, column, existing_type=sa.String(old), type_=sa.String(new), existing_nullable=True)


def downgrade():
    conn = op.get_bind()
    for table, column, old, _new in CHANGES:
        longer = conn.execute(sa.text(f"SELECT count(*) FROM {table} WHERE length({column}) > {old}")).scalar()
        if longer:
            raise RuntimeError(f"{longer} {table}.{column} value(s) exceed {old} characters; downgrade would truncate them.")
    for table, column, old, new in CHANGES:
        op.alter_column(table, column, existing_type=sa.String(new), type_=sa.String(old), existing_nullable=True)
