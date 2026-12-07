"""Batch D1a: commercial learning partners, organization-scoped partner
membership and versioned partner agreements.

- partner_profiles: one optional commercial profile per Organization
  (an Organization listing alone grants nothing).
- partner_members: a user's role inside one partner (no global role).
- partner_agreements (+ partner_agreement_programs): versioned terms. No
  default revenue share: both share columns stay NULL until staff enter
  the approved figure. A trigger freezes every commercial column once a
  version leaves "draft"; amendments are new versions. Each version records
  its settlement method (manual only, for now) and an optional Paystack
  subaccount reference (never bank details).

Purely additive: no existing table or row is changed.

Downgrade drops all four tables and the trigger function. That discards
every partner record, membership and agreement (and is refused by the
database once D1b's sales reference agreements, since D1b must be
downgraded first). Never downgrade production once agreements exist.

Revision ID: d1a0b2c4e6f8
Revises: e0a2c4e6f8b0
"""
from alembic import op
import sqlalchemy as sa

revision = "d1a0b2c4e6f8"
down_revision = "e0a2c4e6f8b0"
branch_labels = None
depends_on = None

PARTNERSHIP_MODELS = "('external_listing', 'hosted', 'co_created', 'sponsored')"
LIABILITY = "('pro_rata', 'wsf', 'partner')"

FREEZE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_partner_agreement_freeze() RETURNS trigger AS $$
BEGIN
  IF OLD.status <> 'draft' AND (
NEW.partner_id IS DISTINCT FROM OLD.partner_id
    OR NEW.reference IS DISTINCT FROM OLD.reference
    OR NEW.version IS DISTINCT FROM OLD.version
    OR NEW.partnership_model IS DISTINCT FROM OLD.partnership_model
    OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
    OR NEW.effective_to IS DISTINCT FROM OLD.effective_to
    OR NEW.currencies::text IS DISTINCT FROM OLD.currencies::text
    OR NEW.partner_share_bps IS DISTINCT FROM OLD.partner_share_bps
    OR NEW.wsf_share_bps IS DISTINCT FROM OLD.wsf_share_bps
    OR NEW.deductions::text IS DISTINCT FROM OLD.deductions::text
    OR NEW.refund_responsibility IS DISTINCT FROM OLD.refund_responsibility
    OR NEW.chargeback_responsibility IS DISTINCT FROM OLD.chargeback_responsibility
    OR NEW.affiliate_commission_bearer IS DISTINCT FROM OLD.affiliate_commission_bearer
    OR NEW.payout_terms IS DISTINCT FROM OLD.payout_terms
    OR NEW.minimum_payout::text IS DISTINCT FROM OLD.minimum_payout::text
    OR NEW.holding_days IS DISTINCT FROM OLD.holding_days
    OR NEW.certificate_eligible IS DISTINCT FROM OLD.certificate_eligible
    OR NEW.circle_eligible IS DISTINCT FROM OLD.circle_eligible
    OR NEW.lifetime_eligible IS DISTINCT FROM OLD.lifetime_eligible
    OR NEW.affiliate_eligible IS DISTINCT FROM OLD.affiliate_eligible
    OR NEW.bundle_eligible IS DISTINCT FROM OLD.bundle_eligible
    OR NEW.sponsorship_terms IS DISTINCT FROM OLD.sponsorship_terms
    OR NEW.purchasing_arrangement IS DISTINCT FROM OLD.purchasing_arrangement
    OR NEW.support_contact IS DISTINCT FROM OLD.support_contact
    OR NEW.refund_terms_url IS DISTINCT FROM OLD.refund_terms_url
    OR NEW.certificate_issuer IS DISTINCT FROM OLD.certificate_issuer
    OR NEW.settlement_method IS DISTINCT FROM OLD.settlement_method
    OR NEW.paystack_subaccount_code IS DISTINCT FROM OLD.paystack_subaccount_code
  ) THEN
    RAISE EXCEPTION USING MESSAGE = 'approved partner agreement terms are immutable (agreement ' || OLD.id || ')';
  END IF;
  IF OLD.status <> 'draft' AND NEW.status = 'draft' THEN
    RAISE EXCEPTION USING MESSAGE = 'an approved partner agreement cannot return to draft (agreement ' || OLD.id || ')';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""
FREEZE_TRIGGER_SQL = (
    'CREATE TRIGGER trg_partner_agreement_freeze BEFORE UPDATE ON partner_agreements FOR EACH ROW EXECUTE FUNCTION wsf_partner_agreement_freeze();'
)


def upgrade():
    op.create_table(
        "partner_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False, unique=True),
        sa.Column("partnership_inquiry_id", sa.Integer(),
                  sa.ForeignKey("partnership_inquiries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("partnership_model", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="inquiry"),
        sa.Column("status_reason", sa.String(500)),
        sa.Column("status_changed_at", sa.DateTime(timezone=True)),
        sa.Column("primary_contact_name", sa.String(200)),
        sa.Column("primary_contact_email", sa.String(255)),
        sa.Column("primary_contact_phone", sa.String(50)),
        sa.Column("business_email", sa.String(255)),
        sa.Column("business_phone", sa.String(50)),
        sa.Column("business_address", sa.Text()),
        sa.Column("internal_notes", sa.Text()),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_to", sa.Date()),
        sa.Column("currencies", sa.JSON(), nullable=False),
        sa.Column("financially_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payout_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('inquiry', 'applied', 'under_review', 'approved', 'active', 'suspended', "
                           "'terminated', 'archived')", name="ck_partner_profiles_status"),
        sa.CheckConstraint(f"partnership_model IN {PARTNERSHIP_MODELS}", name="ck_partner_profiles_model"),
    )
    op.create_table(
        "partner_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("partner_profiles.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("added_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'content_editor', 'finance_viewer', 'reporting_viewer')",
                           name="ck_partner_members_role"),
        sa.UniqueConstraint("partner_id", "user_id", name="uq_partner_members_partner_user"),
    )
    op.create_table(
        "partner_agreements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("partner_profiles.id"), nullable=False, index=True),
        sa.Column("reference", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("supersedes_id", sa.Integer(), sa.ForeignKey("partner_agreements.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("partnership_model", sa.String(30), nullable=False),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_to", sa.Date()),
        sa.Column("currencies", sa.JSON(), nullable=False),
        sa.Column("partner_share_bps", sa.Integer()),
        sa.Column("wsf_share_bps", sa.Integer()),
        sa.Column("deductions", sa.JSON(), nullable=False),
        sa.Column("refund_responsibility", sa.String(20)),
        sa.Column("chargeback_responsibility", sa.String(20)),
        sa.Column("affiliate_commission_bearer", sa.String(20)),
        sa.Column("payout_terms", sa.Text()),
        sa.Column("minimum_payout", sa.JSON(), nullable=False),
        sa.Column("holding_days", sa.Integer()),
        sa.Column("settlement_method", sa.String(20), nullable=False, server_default="manual"),
        sa.Column("paystack_subaccount_code", sa.String(60)),
        sa.Column("certificate_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("circle_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("lifetime_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("affiliate_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("bundle_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sponsorship_terms", sa.Text()),
        sa.Column("purchasing_arrangement", sa.Text()),
        sa.Column("support_contact", sa.String(300)),
        sa.Column("refund_terms_url", sa.String(500)),
        sa.Column("certificate_issuer", sa.String(200)),
        sa.Column("internal_notes", sa.Text()),
        sa.Column("status_reason", sa.String(500)),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("activated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'approved', 'active', 'suspended', 'superseded', 'terminated')",
                           name="ck_partner_agreements_status"),
        sa.CheckConstraint(f"partnership_model IN {PARTNERSHIP_MODELS}", name="ck_partner_agreements_model"),
        sa.CheckConstraint("version >= 1", name="ck_partner_agreements_version"),
        sa.CheckConstraint("partner_share_bps IS NULL OR (partner_share_bps BETWEEN 0 AND 10000)",
                           name="ck_partner_agreements_partner_bps"),
        sa.CheckConstraint("(partner_share_bps IS NULL AND wsf_share_bps IS NULL) OR "
                           "(partner_share_bps + wsf_share_bps = 10000)", name="ck_partner_agreements_shares_sum"),
        sa.CheckConstraint("holding_days IS NULL OR holding_days BETWEEN 0 AND 365",
                           name="ck_partner_agreements_holding_days"),
        sa.CheckConstraint("effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
                           name="ck_partner_agreements_dates"),
        sa.CheckConstraint(f"refund_responsibility IS NULL OR refund_responsibility IN {LIABILITY}",
                           name="ck_partner_agreements_refund_rule"),
        sa.CheckConstraint(f"chargeback_responsibility IS NULL OR chargeback_responsibility IN {LIABILITY}",
                           name="ck_partner_agreements_chargeback_rule"),
        sa.CheckConstraint("affiliate_commission_bearer IS NULL OR affiliate_commission_bearer IN "
                           "('wsf', 'partner', 'shared')", name="ck_partner_agreements_affiliate_bearer"),
        sa.CheckConstraint("settlement_method IN ('manual', 'paystack_split')",
                           name="ck_partner_agreements_settlement"),
        sa.UniqueConstraint("partner_id", "reference", "version", name="uq_partner_agreements_ref_version"),
    )
    op.create_index("uq_partner_agreements_active_reference", "partner_agreements", ["partner_id", "reference"],
                    unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_table(
        "partner_agreement_programs",
        sa.Column("agreement_id", sa.Integer(), sa.ForeignKey("partner_agreements.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id"), primary_key=True),
    )
    # Frozen copy of app/models/partners.py's trigger SQL at this revision.
    op.execute(FREEZE_FUNCTION_SQL)
    op.execute(FREEZE_TRIGGER_SQL)


def downgrade():
    # D7.6: never silently drop financial or audit history. Restore from a
    # backup instead if this revision really has to be undone.
    kept = op.get_bind().execute(sa.text("SELECT count(*) FROM partner_agreements WHERE status <> 'draft'")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} approved or activated partner agreement(s) would be lost.")
    op.execute("DROP TRIGGER IF EXISTS trg_partner_agreement_freeze ON partner_agreements")
    op.execute("DROP FUNCTION IF EXISTS wsf_partner_agreement_freeze()")
    op.drop_table("partner_agreement_programs")
    op.drop_index("uq_partner_agreements_active_reference", table_name="partner_agreements")
    op.drop_table("partner_agreements")
    op.drop_table("partner_members")
    op.drop_table("partner_profiles")
