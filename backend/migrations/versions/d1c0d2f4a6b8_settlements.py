"""Batch D1c: manual settlement records.

(Simplified before deployment: this revision used to create payouts with a
propose/approve/complete workflow and finalized monthly statements. It
now creates one append-only table.)

- settlements: one manual payment to a partner or affiliate
  ("settlement"), or money received back from one ("recovery"), recorded
  once with its external reference (unique per currency), the date paid,
  the recording administrator and a frozen list of the sales/conversions
  it covered. Append-only (reuses wsf_append_only() from D1b). No bank
  details are stored.

Purely additive.

Downgrade drops the table. It refuses while any settlement exists (the
record of a real payment would be lost); restore from a backup instead.

Revision ID: d1c0d2f4a6b8
Revises: d1b0c2e4f6a8
"""
from alembic import op
import sqlalchemy as sa

revision = "d1c0d2f4a6b8"
down_revision = "d1b0c2e4f6a8"
branch_labels = None
depends_on = None

SETTLEMENT_TRIGGER_SQL = ("CREATE TRIGGER trg_settlements_append_only BEFORE UPDATE OR DELETE ON settlements "
                          "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")


def upgrade():
    op.create_table(
        "settlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("party_type", sa.String(20), nullable=False),
        sa.Column("party_id", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("external_reference", sa.String(120), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("payment_method", sa.String(60)),
        sa.Column("note", sa.String(1000)),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('settlement', 'recovery')", name="ck_settlements_kind"),
        sa.CheckConstraint("party_type IN ('partner', 'affiliate')", name="ck_settlements_party_type"),
        sa.CheckConstraint("amount_minor > 0", name="ck_settlements_amount"),
        sa.UniqueConstraint("currency", "external_reference", name="uq_settlements_external_reference"),
    )
    op.create_index("ix_settlements_party", "settlements", ["party_type", "party_id", "currency"])
    op.execute(SETTLEMENT_TRIGGER_SQL)


def downgrade():
    # D7.6: never silently drop financial or audit history. Restore from a
    # backup instead if this revision really has to be undone.
    kept = op.get_bind().execute(sa.text("SELECT count(*) FROM settlements")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} settlement record(s) would be lost.")
    op.execute("DROP TRIGGER IF EXISTS trg_settlements_append_only ON settlements")
    op.drop_index("ix_settlements_party", table_name="settlements")
    op.drop_table("settlements")
