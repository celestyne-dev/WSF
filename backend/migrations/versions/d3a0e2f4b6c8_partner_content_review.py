"""Batch D3a: partner-authored drafts, staff review and organization-scoped media.

- learning_programs.review_status (NULL for every existing and WSF-authored
  programme, so nothing existing changes) and approved_content_hash.
- learning_program_reviews: append-only review history (UPDATE refused by
  wsf_append_only() from D1b; an account deletion may still null the author).
- media.organization_id: which organization uploaded a media item through the
  partner portal (NULL for all existing media).

- wsf_append_only() also tolerates the account-deletion SET NULL of
  financial_statements.finalized_by_id (before this, deleting an account
  that had finalized a statement failed). Nothing else about the function
  changes; downgrade restores the D1b body.

Purely additive; no existing row is modified.

Downgrade drops the review history and the three columns (partner review
state is LOST). Never downgrade a database with partner courses under review.

Revision ID: d3a0e2f4b6c8
Revises: d1c0d2f4a6b8
"""
from alembic import op
import sqlalchemy as sa

revision = "d3a0e2f4b6c8"
down_revision = "d1c0d2f4a6b8"
branch_labels = None
depends_on = None

REVIEW_TRIGGER_SQL = ("CREATE TRIGGER trg_learning_program_reviews_append_only BEFORE UPDATE ON "
                      "learning_program_reviews FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")
APPEND_ONLY_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_append_only() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE'
     AND (to_jsonb(NEW) - 'created_by_id' - 'recorded_by_id' - 'finalized_by_id')
       = (to_jsonb(OLD) - 'created_by_id' - 'recorded_by_id' - 'finalized_by_id')
  THEN
    RETURN NEW;  -- only an account-deletion SET NULL of the actor column
  END IF;
  RAISE EXCEPTION USING MESSAGE = TG_TABLE_NAME || ' is append-only: post a reversal or adjustment instead';
END;
$$ LANGUAGE plpgsql;
"""
D1B_APPEND_ONLY_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_append_only() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE'
     AND (to_jsonb(NEW) - 'created_by_id' - 'recorded_by_id') = (to_jsonb(OLD) - 'created_by_id' - 'recorded_by_id')
  THEN
    RETURN NEW;  -- only an account-deletion SET NULL of the author column
  END IF;
  RAISE EXCEPTION USING MESSAGE = TG_TABLE_NAME || ' is append-only: post a reversal or adjustment instead';
END;
$$ LANGUAGE plpgsql;
"""
ACTIONS = ("created", "submitted", "withdrawn", "changes_requested", "approved", "published", "reopened")


def upgrade():
    op.execute(APPEND_ONLY_FUNCTION_SQL)
    op.add_column("learning_programs", sa.Column("review_status", sa.String(20), nullable=True))
    op.add_column("learning_programs", sa.Column("approved_content_hash", sa.String(64), nullable=True))
    op.create_index("ix_learning_programs_review_status", "learning_programs", ["review_status"])

    op.add_column("media", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_media_organization_id", "media", "organizations", ["organization_id"], ["id"])
    op.create_index("ix_media_organization_id", "media", ["organization_id"])

    op.create_table(
        "learning_program_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("learning_program_id", sa.Integer(),
                  sa.ForeignKey("learning_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("partner_profiles.id"), nullable=True),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("action IN ('" + "','".join(ACTIONS) + "')", name="ck_learning_program_reviews_action"),
    )
    op.create_index("ix_learning_program_reviews_learning_program_id", "learning_program_reviews",
                    ["learning_program_id"])
    op.create_index("ix_learning_program_reviews_partner_id", "learning_program_reviews", ["partner_id"])
    op.execute(REVIEW_TRIGGER_SQL)


def downgrade():
    # D7.6: never silently drop financial or audit history. Restore from a
    # backup instead if this revision really has to be undone.
    kept = op.get_bind().execute(sa.text("SELECT count(*) FROM learning_program_reviews")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} partner course review history record(s) would be lost.")
    op.execute("DROP TRIGGER IF EXISTS trg_learning_program_reviews_append_only ON learning_program_reviews")
    op.drop_index("ix_learning_program_reviews_partner_id", table_name="learning_program_reviews")
    op.drop_index("ix_learning_program_reviews_learning_program_id", table_name="learning_program_reviews")
    op.drop_table("learning_program_reviews")
    op.drop_index("ix_media_organization_id", table_name="media")
    op.drop_constraint("fk_media_organization_id", "media", type_="foreignkey")
    op.drop_column("media", "organization_id")
    op.drop_index("ix_learning_programs_review_status", table_name="learning_programs")
    op.drop_column("learning_programs", "approved_content_hash")
    op.drop_column("learning_programs", "review_status")
    op.execute(D1B_APPEND_ONLY_FUNCTION_SQL)
