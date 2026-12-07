"""Batch D6a: affiliate marketing and commission tracking.

- affiliates, affiliate_agreements (versioned approved terms; one active
  per affiliate), affiliate_codes, affiliate_visit_daily (aggregate,
  consented visits only), affiliate_conversions (one per VERIFIED payment;
  snapshot frozen by trigger; only review and dispute state can change).
- ledger_entries.affiliate_conversion_id (nullable) and the new entry type
  'commission_reversal' (commission withdrawn after staff review).
- resource_payments.affiliate_snapshot: the referral accepted at checkout
  start (NULL for every existing payment).

Purely additive: no existing row, price or ledger entry is modified. The
commerce activation flags affiliateProgram and affiliatePayouts stay off.

Downgrade drops all of it. It refuses while any affiliate conversion or
affiliate ledger entry exists (that would erase commission obligations).

Revision ID: d6a2c4e6f8b0
Revises: d5c1e3f5a7b9
"""
from alembic import op
import sqlalchemy as sa

revision = "d6a2c4e6f8b0"
down_revision = "d5c1e3f5a7b9"
branch_labels = None
depends_on = None

CREATE_SQL = """
CREATE TABLE affiliates (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	display_name VARCHAR(120) NOT NULL, 
	kind VARCHAR(30) NOT NULL, 
	organization_id INTEGER, 
	partner_id INTEGER, 
	status VARCHAR(20) DEFAULT 'applied' NOT NULL, 
	status_reason VARCHAR(500), 
	status_changed_at TIMESTAMP WITH TIME ZONE, 
	application_note TEXT, 
	website_url VARCHAR(500), 
	internal_notes TEXT, 
	payout_eligible BOOLEAN DEFAULT false NOT NULL, 
	created_by_id INTEGER, 
	reviewed_by_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_affiliates_status CHECK (status IN ('applied', 'approved', 'suspended', 'terminated', 'rejected')), 
	CONSTRAINT ck_affiliates_kind CHECK (kind IN ('creator', 'coach', 'trainer', 'community_leader', 'organization', 'partner')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE SET NULL, 
	FOREIGN KEY(partner_id) REFERENCES partner_profiles (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_affiliates_user_id ON affiliates (user_id);
CREATE TABLE affiliate_agreements (
	id SERIAL NOT NULL, 
	affiliate_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	reference VARCHAR(60) NOT NULL, 
	status VARCHAR(20) DEFAULT 'draft' NOT NULL, 
	commission_kind VARCHAR(20) NOT NULL, 
	commission_bps INTEGER, 
	commission_fixed JSON, 
	basis VARCHAR(30) DEFAULT 'amount_paid' NOT NULL, 
	currencies JSON NOT NULL, 
	scope VARCHAR(20) DEFAULT 'selected' NOT NULL, 
	targets JSON NOT NULL, 
	partner_courses_eligible BOOLEAN DEFAULT false NOT NULL, 
	attribution_days INTEGER, 
	holding_days INTEGER, 
	minimum_payout JSON, 
	payout_terms TEXT, 
	terms_document_reference VARCHAR(200), 
	recurring_commission BOOLEAN DEFAULT false NOT NULL, 
	effective_from DATE, 
	expires_on DATE, 
	created_by_id INTEGER, 
	activated_by_id INTEGER, 
	activated_at TIMESTAMP WITH TIME ZONE, 
	ended_at TIMESTAMP WITH TIME ZONE, 
	end_reason VARCHAR(500), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_affiliate_agreements_status CHECK (status IN ('draft', 'active', 'superseded', 'terminated')), 
	CONSTRAINT ck_affiliate_agreements_kind CHECK (commission_kind IN ('percentage', 'fixed')), 
	CONSTRAINT ck_affiliate_agreements_basis CHECK (basis IN ('amount_paid')), 
	CONSTRAINT ck_affiliate_agreements_bps CHECK (commission_bps IS NULL OR (commission_bps BETWEEN 1 AND 10000)), 
	CONSTRAINT ck_affiliate_agreements_attribution CHECK (attribution_days IS NULL OR attribution_days BETWEEN 1 AND 3650), 
	CONSTRAINT ck_affiliate_agreements_holding CHECK (holding_days IS NULL OR holding_days BETWEEN 0 AND 3650), 
	CONSTRAINT ck_affiliate_agreements_no_recurring CHECK (recurring_commission = false), 
	CONSTRAINT ck_affiliate_agreements_scope CHECK (scope IN ('all', 'selected')), 
	CONSTRAINT uq_affiliate_agreements_version UNIQUE (affiliate_id, version), 
	FOREIGN KEY(affiliate_id) REFERENCES affiliates (id), 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(activated_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX uq_affiliate_agreements_one_active ON affiliate_agreements (affiliate_id) WHERE status = 'active';
CREATE INDEX ix_affiliate_agreements_affiliate_id ON affiliate_agreements (affiliate_id);
CREATE TABLE affiliate_codes (
	id SERIAL NOT NULL, 
	affiliate_id INTEGER NOT NULL, 
	code VARCHAR(32) NOT NULL, 
	status VARCHAR(10) DEFAULT 'active' NOT NULL, 
	created_by_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	retired_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_affiliate_codes_status CHECK (status IN ('active', 'retired')), 
	FOREIGN KEY(affiliate_id) REFERENCES affiliates (id), 
	UNIQUE (code), 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_affiliate_codes_affiliate_id ON affiliate_codes (affiliate_id);
CREATE TABLE affiliate_visit_daily (
	id SERIAL NOT NULL, 
	code_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	visits INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_affiliate_visit_daily UNIQUE (code_id, day), 
	CONSTRAINT ck_affiliate_visit_daily_visits CHECK (visits >= 0), 
	FOREIGN KEY(code_id) REFERENCES affiliate_codes (id) ON DELETE CASCADE
);
CREATE TABLE affiliate_conversions (
	id SERIAL NOT NULL, 
	resource_payment_id INTEGER NOT NULL, 
	payment_reference VARCHAR(100) NOT NULL, 
	affiliate_id INTEGER NOT NULL, 
	agreement_id INTEGER NOT NULL, 
	agreement_version INTEGER NOT NULL, 
	terms_snapshot JSON NOT NULL, 
	code VARCHAR(32) NOT NULL, 
	attribution_source VARCHAR(20) NOT NULL, 
	target_type VARCHAR(20) NOT NULL, 
	target_id INTEGER NOT NULL, 
	target_title VARCHAR(300), 
	currency VARCHAR(3) NOT NULL, 
	charged_minor INTEGER NOT NULL, 
	commission_minor INTEGER NOT NULL, 
	commission_capped BOOLEAN DEFAULT false NOT NULL, 
	bearer VARCHAR(10) NOT NULL, 
	partner_sale_id INTEGER, 
	recognized_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	available_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	review_status VARCHAR(10) DEFAULT 'clear' NOT NULL, 
	flags JSON NOT NULL, 
	review_note VARCHAR(1000), 
	reviewed_by_id INTEGER, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	dispute_status VARCHAR(10) DEFAULT 'none' NOT NULL, 
	chargeback_minor INTEGER, 
	chargeback_reference VARCHAR(120), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_affiliate_conversions_source CHECK (attribution_source IN ('checkout_code', 'link')), 
	CONSTRAINT ck_affiliate_conversions_target CHECK (target_type IN ('resource', 'course', 'bundle')), 
	CONSTRAINT ck_affiliate_conversions_bearer CHECK (bearer IN ('wsf', 'partner', 'shared')), 
	CONSTRAINT ck_affiliate_conversions_review CHECK (review_status IN ('clear', 'held', 'rejected')), 
	CONSTRAINT ck_affiliate_conversions_dispute CHECK (dispute_status IN ('none', 'open', 'won', 'lost')), 
	CONSTRAINT ck_affiliate_conversions_amounts CHECK (charged_minor > 0 AND commission_minor >= 0 AND commission_minor <= charged_minor), 
	CONSTRAINT ck_affiliate_conversions_chargeback CHECK (chargeback_minor IS NULL OR (chargeback_minor > 0 AND chargeback_minor <= charged_minor)), 
	UNIQUE (resource_payment_id), 
	FOREIGN KEY(resource_payment_id) REFERENCES resource_payments (id), 
	UNIQUE (payment_reference), 
	FOREIGN KEY(affiliate_id) REFERENCES affiliates (id), 
	FOREIGN KEY(agreement_id) REFERENCES affiliate_agreements (id), 
	FOREIGN KEY(partner_sale_id) REFERENCES partner_sales (id), 
	FOREIGN KEY(reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_affiliate_conversions_affiliate_id ON affiliate_conversions (affiliate_id);
"""

FREEZE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_affiliate_conversion_freeze() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION USING MESSAGE = 'affiliate conversions cannot be deleted';
  END IF;
  IF (to_jsonb(NEW) - 'review_status' - 'flags' - 'review_note' - 'reviewed_by_id' - 'reviewed_at'
      - 'dispute_status' - 'chargeback_minor' - 'chargeback_reference' - 'updated_at')
     IS DISTINCT FROM
     (to_jsonb(OLD) - 'review_status' - 'flags' - 'review_note' - 'reviewed_by_id' - 'reviewed_at'
      - 'dispute_status' - 'chargeback_minor' - 'chargeback_reference' - 'updated_at')
  THEN
    RAISE EXCEPTION USING MESSAGE = 'affiliate conversion snapshots are immutable (conversion ' || OLD.id || ')';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""

NEW_TYPES = "'sale_allocation', 'fee_adjustment', 'tax_adjustment', 'refund_adjustment', 'chargeback_adjustment', 'chargeback_reversal', 'manual_adjustment', 'adjustment_reversal', 'commission_allocation', 'commission_reversal', 'payout_reserved', 'payout_released', 'payout_completed'"
OLD_TYPES = "'sale_allocation', 'fee_adjustment', 'tax_adjustment', 'refund_adjustment', 'chargeback_adjustment', 'chargeback_reversal', 'manual_adjustment', 'adjustment_reversal', 'commission_allocation', 'payout_reserved', 'payout_released', 'payout_completed'"


def upgrade():
    op.execute(CREATE_SQL)
    op.execute(FREEZE_FUNCTION_SQL)
    op.execute("CREATE TRIGGER trg_affiliate_conversions_freeze BEFORE UPDATE OR DELETE ON affiliate_conversions "
               "FOR EACH ROW EXECUTE FUNCTION wsf_affiliate_conversion_freeze();")
    op.add_column("resource_payments", sa.Column("affiliate_snapshot", sa.JSON(), nullable=True))
    op.add_column("ledger_entries", sa.Column("affiliate_conversion_id", sa.Integer(), nullable=True))
    op.create_foreign_key("ledger_entries_affiliate_conversion_id_fkey", "ledger_entries", "affiliate_conversions",
                          ["affiliate_conversion_id"], ["id"])
    op.create_index("ix_ledger_entries_affiliate_conversion_id", "ledger_entries", ["affiliate_conversion_id"])
    op.drop_constraint("ck_ledger_entries_type", "ledger_entries", type_="check")
    op.create_check_constraint("ck_ledger_entries_type", "ledger_entries", f"entry_type IN ({NEW_TYPES})")


def downgrade():
    bind = op.get_bind()
    used = bind.execute(sa.text(
        "SELECT (SELECT count(*) FROM affiliate_conversions) + "
        "(SELECT count(*) FROM ledger_entries WHERE party_type = 'affiliate' OR entry_type = 'commission_reversal')"
    )).scalar()
    if used:
        raise RuntimeError("Affiliate commissions are recorded; refusing to drop them. Restore from backup instead.")
    op.drop_constraint("ck_ledger_entries_type", "ledger_entries", type_="check")
    op.create_check_constraint("ck_ledger_entries_type", "ledger_entries", f"entry_type IN ({OLD_TYPES})")
    op.drop_index("ix_ledger_entries_affiliate_conversion_id", table_name="ledger_entries")
    op.drop_constraint("ledger_entries_affiliate_conversion_id_fkey", "ledger_entries", type_="foreignkey")
    op.drop_column("ledger_entries", "affiliate_conversion_id")
    op.drop_column("resource_payments", "affiliate_snapshot")
    op.execute("DROP TABLE affiliate_conversions")
    op.execute("DROP FUNCTION IF EXISTS wsf_affiliate_conversion_freeze()")
    op.execute("DROP TABLE affiliate_visit_daily")
    op.execute("DROP TABLE affiliate_codes")
    op.execute("DROP TABLE affiliate_agreements")
    op.execute("DROP TABLE affiliates")
