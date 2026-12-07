"""Batch D1b: partner sales, sale refunds/chargebacks and the append-only
ledger.

- resource_payments.commercial_snapshot JSON NULL: server-built partner
  terms/price snapshot taken at checkout initialization (NULL for every
  existing and every ordinary WSF payment).
- partner_sales: one immutable financial snapshot per verified partner
  payment (unique on the payment); only fee/tax/dispute reconciliation
  columns may change (trigger).
- sale_adjustments: refunds and chargebacks recorded against a sale
  (append-only trigger).
- ledger_entries: append-only partner/affiliate ledger with a unique
  idempotency key and unique reversal link (append-only trigger; an
  account-deletion SET NULL of the author column is the one allowed
  UPDATE).

Purely additive.

Downgrade drops the three tables, the triggers and the column: every
recorded sale, refund, chargeback and ledger entry is LOST. Never
downgrade a database that holds real financial records; restore from a
backup instead.

Revision ID: d1b0c2e4f6a8
Revises: d1a0b2c4e6f8
"""
from alembic import op
import sqlalchemy as sa

revision = "d1b0c2e4f6a8"
down_revision = "d1a0b2c4e6f8"
branch_labels = None
depends_on = None

# Frozen copies of app/models/finance.py's SQL at this revision.
APPEND_ONLY_FUNCTION_SQL = """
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
SALE_FREEZE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_partner_sale_freeze() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION USING MESSAGE = 'partner sales cannot be deleted';
  END IF;
  IF (to_jsonb(NEW) - 'fee_status' - 'fee_minor' - 'tax_status' - 'tax_minor' - 'dispute_status' - 'updated_at')
     IS DISTINCT FROM
     (to_jsonb(OLD) - 'fee_status' - 'fee_minor' - 'tax_status' - 'tax_minor' - 'dispute_status' - 'updated_at')
  THEN
    RAISE EXCEPTION USING MESSAGE = 'partner sale snapshots are immutable (sale ' || OLD.id || ')';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""
TRIGGERS_SQL = ('CREATE TRIGGER trg_ledger_entries_append_only BEFORE UPDATE OR DELETE ON ledger_entries FOR EACH ROW EXECUTE FUNCTION wsf_append_only();', 'CREATE TRIGGER trg_sale_adjustments_append_only BEFORE UPDATE OR DELETE ON sale_adjustments FOR EACH ROW EXECUTE FUNCTION wsf_append_only();', 'CREATE TRIGGER trg_partner_sales_freeze BEFORE UPDATE OR DELETE ON partner_sales FOR EACH ROW EXECUTE FUNCTION wsf_partner_sale_freeze();')

RECON = "('not_deducted', 'unknown', 'reconciled')"
ENTRY_TYPES = ("('sale_allocation', 'fee_adjustment', 'tax_adjustment', 'refund_adjustment', "
               "'chargeback_adjustment', 'chargeback_reversal', 'manual_adjustment', 'adjustment_reversal', "
               "'commission_allocation', 'payout_reserved', 'payout_released', 'payout_completed')")


def upgrade():
    op.add_column("resource_payments", sa.Column("commercial_snapshot", sa.JSON(), nullable=True))
    op.create_table(
        "partner_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("resource_payment_id", sa.Integer(), sa.ForeignKey("resource_payments.id"), nullable=False,
                  unique=True),
        sa.Column("payment_reference", sa.String(100), nullable=False, unique=True),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("partner_profiles.id"), nullable=False, index=True),
        sa.Column("agreement_id", sa.Integer(), sa.ForeignKey("partner_agreements.id"), nullable=False, index=True),
        sa.Column("agreement_version", sa.Integer(), nullable=False),
        sa.Column("terms_snapshot", sa.JSON(), nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id"), nullable=False,
                  index=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("list_price_minor", sa.Integer(), nullable=False),
        sa.Column("discount_minor", sa.Integer(), nullable=False),
        sa.Column("charged_minor", sa.Integer(), nullable=False),
        sa.Column("partner_share_minor", sa.Integer(), nullable=False),
        sa.Column("wsf_share_minor", sa.Integer(), nullable=False),
        sa.Column("affiliate_commission_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("affiliate_commission_bearer", sa.String(20)),
        sa.Column("fee_status", sa.String(20), nullable=False),
        sa.Column("fee_minor", sa.Integer()),
        sa.Column("tax_status", sa.String(20), nullable=False),
        sa.Column("tax_minor", sa.Integer()),
        sa.Column("dispute_status", sa.String(10), nullable=False, server_default="none"),
        sa.Column("recognized_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"fee_status IN {RECON}", name="ck_partner_sales_fee_status"),
        sa.CheckConstraint(f"tax_status IN {RECON}", name="ck_partner_sales_tax_status"),
        sa.CheckConstraint("dispute_status IN ('none', 'open', 'won', 'lost')", name="ck_partner_sales_dispute_status"),
        sa.CheckConstraint("list_price_minor >= 0 AND discount_minor >= 0 AND charged_minor > 0",
                           name="ck_partner_sales_amounts"),
        sa.CheckConstraint("charged_minor = list_price_minor - discount_minor", name="ck_partner_sales_charged"),
        sa.CheckConstraint("partner_share_minor >= 0 AND wsf_share_minor >= 0 AND affiliate_commission_minor >= 0 "
                           "AND partner_share_minor + wsf_share_minor + affiliate_commission_minor = charged_minor",
                           name="ck_partner_sales_split"),
        sa.CheckConstraint("fee_minor IS NULL OR (fee_minor >= 0 AND fee_minor <= charged_minor)",
                           name="ck_partner_sales_fee"),
        sa.CheckConstraint("tax_minor IS NULL OR (tax_minor >= 0 AND tax_minor <= charged_minor)",
                           name="ck_partner_sales_tax"),
    )
    op.create_table(
        "sale_adjustments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("partner_sales.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("external_reference", sa.String(120), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('refund', 'chargeback')", name="ck_sale_adjustments_kind"),
        sa.CheckConstraint("amount_minor > 0", name="ck_sale_adjustments_amount"),
        sa.UniqueConstraint("sale_id", "kind", "external_reference", name="uq_sale_adjustments_reference"),
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("party_type", sa.String(20), nullable=False),
        sa.Column("party_id", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("entry_type", sa.String(30), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("reserved_minor", sa.BigInteger(), nullable=False),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("partner_sales.id"), nullable=True, index=True),
        sa.Column("adjustment_id", sa.Integer(), sa.ForeignKey("sale_adjustments.id"), nullable=True),
        sa.Column("payout_id", sa.Integer(), nullable=True, index=True),
        sa.Column("source_reference", sa.String(120)),
        sa.Column("reverses_entry_id", sa.Integer(), sa.ForeignKey("ledger_entries.id"), nullable=True, unique=True),
        sa.Column("idempotency_key", sa.String(160), nullable=False, unique=True),
        sa.Column("memo", sa.String(500)),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("effective_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("party_type IN ('partner', 'affiliate')", name="ck_ledger_entries_party_type"),
        sa.CheckConstraint(f"entry_type IN {ENTRY_TYPES}", name="ck_ledger_entries_type"),
        sa.CheckConstraint("amount_minor <> 0 OR reserved_minor <> 0", name="ck_ledger_entries_nonzero"),
    )
    op.create_index("ix_ledger_entries_party", "ledger_entries", ["party_type", "party_id", "currency"])
    op.execute(APPEND_ONLY_FUNCTION_SQL)
    op.execute(SALE_FREEZE_FUNCTION_SQL)
    for statement in TRIGGERS_SQL:
        op.execute(statement)


def downgrade():
    # D7.6: never silently drop financial or audit history. Restore from a
    # backup instead if this revision really has to be undone.
    kept = op.get_bind().execute(sa.text("SELECT (SELECT count(*) FROM ledger_entries) + (SELECT count(*) FROM partner_sales)")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} partner sale and ledger record(s) would be lost.")
    for table, trigger in (("ledger_entries", "trg_ledger_entries_append_only"),
                           ("sale_adjustments", "trg_sale_adjustments_append_only"),
                           ("partner_sales", "trg_partner_sales_freeze")):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger} ON {table}")
    op.drop_index("ix_ledger_entries_party", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_table("sale_adjustments")
    op.drop_table("partner_sales")
    op.execute("DROP FUNCTION IF EXISTS wsf_partner_sale_freeze()")
    op.execute("DROP FUNCTION IF EXISTS wsf_append_only()")
    op.drop_column("resource_payments", "commercial_snapshot")
