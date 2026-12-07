"""Batch D1c: manual payouts and finalized monthly statements.

- payouts: proposals, approvals (ledger reservation), completion with the
  external payment reference and date (CHECK requires both), rejection,
  cancellation, failure and reconciliation. One open payout per party and
  currency (partial unique index) and one payout per external reference
  per currency (partial unique index). No bank details are stored.
- financial_statements: finalized statement snapshots, one per party,
  currency and month; append-only (reuses wsf_append_only() from D1b).
- ledger_entries.payout_id gets its foreign key to payouts.

Purely additive.

Downgrade drops both tables (all payout records and finalized statements
are LOST; the ledger entries they produced remain, without the payout
link). Never downgrade a database holding real payouts.

Revision ID: d1c0d2f4a6b8
Revises: d1b0c2e4f6a8
"""
from alembic import op
import sqlalchemy as sa

revision = "d1c0d2f4a6b8"
down_revision = "d1b0c2e4f6a8"
branch_labels = None
depends_on = None

STATEMENT_TRIGGER_SQL = 'CREATE TRIGGER trg_financial_statements_append_only BEFORE UPDATE OR DELETE ON financial_statements FOR EACH ROW EXECUTE FUNCTION wsf_append_only();'


def upgrade():
    op.create_table(
        "payouts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("party_type", sa.String(20), nullable=False),
        sa.Column("party_id", sa.Integer(), nullable=False, index=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("period_label", sa.String(20)),
        sa.Column("note", sa.String(1000)),
        sa.Column("eligible_at_proposal_minor", sa.BigInteger(), nullable=False),
        sa.Column("proposed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("proposed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("completed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_reason", sa.String(500)),
        sa.Column("payment_method", sa.String(60)),
        sa.Column("external_reference", sa.String(120)),
        sa.Column("paid_on", sa.Date()),
        sa.Column("reconciled_at", sa.DateTime(timezone=True)),
        sa.Column("reconciled_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reconciliation_note", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'completed', 'rejected', 'cancelled', 'failed')",
                           name="ck_payouts_status"),
        sa.CheckConstraint("party_type IN ('partner', 'affiliate')", name="ck_payouts_party_type"),
        sa.CheckConstraint("amount_minor > 0", name="ck_payouts_amount"),
        sa.CheckConstraint("status <> 'completed' OR (external_reference IS NOT NULL AND paid_on IS NOT NULL)",
                           name="ck_payouts_completion_evidence"),
    )
    op.create_index("uq_payouts_one_open", "payouts", ["party_type", "party_id", "currency"], unique=True,
                    postgresql_where=sa.text("status IN ('proposed', 'approved')"))
    op.create_index("uq_payouts_external_reference", "payouts", ["currency", "external_reference"], unique=True,
                    postgresql_where=sa.text("external_reference IS NOT NULL"))
    op.create_foreign_key("fk_ledger_entries_payout_id", "ledger_entries", "payouts", ["payout_id"], ["id"])
    op.create_table(
        "financial_statements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("party_type", sa.String(20), nullable=False),
        sa.Column("party_id", sa.Integer(), nullable=False, index=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("timezone", sa.String(60), nullable=False),
        sa.Column("period_start_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("finalized_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("party_type IN ('partner', 'affiliate')", name="ck_financial_statements_party_type"),
        sa.UniqueConstraint("party_type", "party_id", "currency", "period", name="uq_financial_statements_period"),
    )
    op.execute(STATEMENT_TRIGGER_SQL)


def downgrade():
    # D7.6: never silently drop financial or audit history. Restore from a
    # backup instead if this revision really has to be undone.
    kept = op.get_bind().execute(sa.text("SELECT (SELECT count(*) FROM payouts) + (SELECT count(*) FROM financial_statements)")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} payout and statement record(s) would be lost.")
    op.execute("DROP TRIGGER IF EXISTS trg_financial_statements_append_only ON financial_statements")
    op.drop_table("financial_statements")
    op.drop_constraint("fk_ledger_entries_payout_id", "ledger_entries", type_="foreignkey")
    op.drop_index("uq_payouts_external_reference", table_name="payouts")
    op.drop_index("uq_payouts_one_open", table_name="payouts")
    op.drop_table("payouts")
