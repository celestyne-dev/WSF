"""Batch D6a: affiliate marketing and commission tracking.

An Affiliate is a person or organization WSF has approved to refer buyers.
Being an affiliate grants NOTHING else: no partner membership, no Studio
role, no content rights (a learning partner who is also an affiliate holds
two separate records).

- AffiliateAgreement: versioned approved terms. A version's terms can only
  be edited while it is a draft; activation needs a financial approver and
  freezes it. Every conversion stores the agreement id, version and a JSON
  snapshot of the terms it was calculated with, so a later version never
  changes a past commission. Nothing has a default rate, attribution
  period, holding period or minimum: each is entered from the approved
  agreement.
- AffiliateCode: public referral codes (random by default; never personal
  data or secrets). Affiliates can't create or change codes.
- AffiliateVisitDaily: AGGREGATE link visits per code per day, counted only
  when the visitor allowed analytics. No IP, device or person is stored.
- AffiliateConversion: one per VERIFIED payment that carried an eligible
  referral (unique on the payment). Commission amounts live in the
  append-only ledger (party_type "affiliate"); only the review and dispute
  state on the conversion can change later.

Amounts are INTEGER minor units of the row's own currency. KES and USD are
never combined.
"""
from app.extensions import db


def _check(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


AFFILIATE_KINDS = ("creator", "coach", "trainer", "community_leader", "organization", "partner")
# applied -> approved <-> suspended -> terminated; applied -> rejected.
AFFILIATE_STATUSES = ("applied", "approved", "suspended", "terminated", "rejected")
AFFILIATE_TRANSITIONS = {
    "applied": ("approved", "rejected"),
    "approved": ("suspended", "terminated"),
    "suspended": ("approved", "terminated"),
    "terminated": (),
    "rejected": (),
}
AGREEMENT_STATUSES = ("draft", "active", "superseded", "terminated")
COMMISSION_KINDS = ("percentage", "fixed")
# What a percentage commission is calculated on. Only one basis exists:
# the amount the buyer actually paid (after any discount). Any other basis
# needs an owner decision first.
COMMISSION_BASES = ("amount_paid",)
COMMISSION_BEARERS = ("wsf", "partner", "shared")
TARGET_TYPES = ("resource", "course", "bundle")
ATTRIBUTION_SOURCES = ("checkout_code", "link")
REVIEW_STATUSES = ("clear", "held", "rejected")
DISPUTE_STATUSES = ("none", "open", "won", "lost")


class Affiliate(db.Model):
    __tablename__ = "affiliates"
    __table_args__ = (
        db.CheckConstraint(_check("status", AFFILIATE_STATUSES), name="ck_affiliates_status"),
        db.CheckConstraint(_check("kind", AFFILIATE_KINDS), name="ck_affiliates_kind"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # The account that signs in to the affiliate dashboard. SET NULL on
    # account deletion: the financial record is retained, unlinked.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), unique=True, index=True)
    display_name = db.Column(db.String(120), nullable=False)  # what buyers and statements show
    kind = db.Column(db.String(30), nullable=False)
    # Optional links for staff context only; neither grants anything.
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id", ondelete="SET NULL"))
    partner_id = db.Column(db.Integer, db.ForeignKey("partner_profiles.id", ondelete="SET NULL"))
    status = db.Column(db.String(20), nullable=False, default="applied", server_default="applied")
    status_reason = db.Column(db.String(500))
    status_changed_at = db.Column(db.DateTime(timezone=True))
    application_note = db.Column(db.Text)   # how and where they would refer people
    website_url = db.Column(db.String(500))
    internal_notes = db.Column(db.Text)
    # Staff switch; payouts also need the affiliatePayouts activation flag.
    payout_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    user = db.relationship("User", foreign_keys=[user_id])
    organization = db.relationship("Organization", foreign_keys=[organization_id])
    partner = db.relationship("PartnerProfile", foreign_keys=[partner_id])
    agreements = db.relationship("AffiliateAgreement", back_populates="affiliate", order_by="AffiliateAgreement.id")
    codes = db.relationship("AffiliateCode", back_populates="affiliate", order_by="AffiliateCode.id")


class AffiliateAgreement(db.Model):
    __tablename__ = "affiliate_agreements"
    __table_args__ = (
        db.CheckConstraint(_check("status", AGREEMENT_STATUSES), name="ck_affiliate_agreements_status"),
        db.CheckConstraint(_check("commission_kind", COMMISSION_KINDS), name="ck_affiliate_agreements_kind"),
        db.CheckConstraint(_check("basis", COMMISSION_BASES), name="ck_affiliate_agreements_basis"),
        db.CheckConstraint("commission_bps IS NULL OR (commission_bps BETWEEN 1 AND 10000)",
                           name="ck_affiliate_agreements_bps"),
        db.CheckConstraint("attribution_days IS NULL OR attribution_days BETWEEN 1 AND 3650",
                           name="ck_affiliate_agreements_attribution"),
        db.CheckConstraint("holding_days IS NULL OR holding_days BETWEEN 0 AND 3650",
                           name="ck_affiliate_agreements_holding"),
        # No recurring commission exists until an owner approves one.
        db.CheckConstraint("recurring_commission = false", name="ck_affiliate_agreements_no_recurring"),
        db.CheckConstraint(_check("scope", ("all", "selected")), name="ck_affiliate_agreements_scope"),
        db.UniqueConstraint("affiliate_id", "version", name="uq_affiliate_agreements_version"),
        db.Index("uq_affiliate_agreements_one_active", "affiliate_id", unique=True,
                 postgresql_where=db.text("status = 'active'")),
    )

    id = db.Column(db.Integer, primary_key=True)
    affiliate_id = db.Column(db.Integer, db.ForeignKey("affiliates.id"), nullable=False, index=True)
    version = db.Column(db.Integer, nullable=False)
    reference = db.Column(db.String(60), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="draft", server_default="draft")

    commission_kind = db.Column(db.String(20), nullable=False, default="percentage")
    commission_bps = db.Column(db.Integer)            # percentage: basis points of the amount paid
    commission_fixed = db.Column(db.JSON)             # fixed: {"KES": minor, "USD": minor}
    basis = db.Column(db.String(30), nullable=False, default="amount_paid", server_default="amount_paid")
    currencies = db.Column(db.JSON, nullable=False, default=list)
    scope = db.Column(db.String(20), nullable=False, default="selected", server_default="selected")
    targets = db.Column(db.JSON, nullable=False, default=list)  # [{"type": "course", "id": 3}, ...]
    partner_courses_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    attribution_days = db.Column(db.Integer)
    holding_days = db.Column(db.Integer)
    minimum_payout = db.Column(db.JSON)               # {"KES": minor}; a missing currency = no minimum agreed
    payout_terms = db.Column(db.Text)
    terms_document_reference = db.Column(db.String(200))  # the signed agreement's reference
    recurring_commission = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    effective_from = db.Column(db.Date)
    expires_on = db.Column(db.Date)                   # last day it applies; NULL = until ended

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    activated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    activated_at = db.Column(db.DateTime(timezone=True))
    ended_at = db.Column(db.DateTime(timezone=True))
    end_reason = db.Column(db.String(500))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    affiliate = db.relationship("Affiliate", back_populates="agreements")


class AffiliateCode(db.Model):
    __tablename__ = "affiliate_codes"
    __table_args__ = (
        db.CheckConstraint(_check("status", ("active", "retired")), name="ck_affiliate_codes_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    affiliate_id = db.Column(db.Integer, db.ForeignKey("affiliates.id"), nullable=False, index=True)
    code = db.Column(db.String(32), nullable=False, unique=True)  # uppercase; never reused
    status = db.Column(db.String(10), nullable=False, default="active", server_default="active")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    retired_at = db.Column(db.DateTime(timezone=True))

    affiliate = db.relationship("Affiliate", back_populates="codes")


class AffiliateVisitDaily(db.Model):
    """Aggregate only: how many consented visits arrived with a code on a
    day. Nothing identifies a visitor."""

    __tablename__ = "affiliate_visit_daily"
    __table_args__ = (
        db.UniqueConstraint("code_id", "day", name="uq_affiliate_visit_daily"),
        db.CheckConstraint("visits >= 0", name="ck_affiliate_visit_daily_visits"),
    )

    id = db.Column(db.Integer, primary_key=True)
    code_id = db.Column(db.Integer, db.ForeignKey("affiliate_codes.id", ondelete="CASCADE"), nullable=False)
    day = db.Column(db.Date, nullable=False)
    visits = db.Column(db.Integer, nullable=False, default=0)


class AffiliateConversion(db.Model):
    __tablename__ = "affiliate_conversions"
    __table_args__ = (
        db.CheckConstraint(_check("attribution_source", ATTRIBUTION_SOURCES), name="ck_affiliate_conversions_source"),
        db.CheckConstraint(_check("target_type", TARGET_TYPES), name="ck_affiliate_conversions_target"),
        db.CheckConstraint(_check("bearer", COMMISSION_BEARERS), name="ck_affiliate_conversions_bearer"),
        db.CheckConstraint(_check("review_status", REVIEW_STATUSES), name="ck_affiliate_conversions_review"),
        db.CheckConstraint(_check("dispute_status", DISPUTE_STATUSES), name="ck_affiliate_conversions_dispute"),
        db.CheckConstraint("charged_minor > 0 AND commission_minor >= 0 AND commission_minor <= charged_minor",
                           name="ck_affiliate_conversions_amounts"),
        db.CheckConstraint("chargeback_minor IS NULL OR (chargeback_minor > 0 AND chargeback_minor <= charged_minor)",
                           name="ck_affiliate_conversions_chargeback"),
    )

    id = db.Column(db.Integer, primary_key=True)
    resource_payment_id = db.Column(db.Integer, db.ForeignKey("resource_payments.id"), nullable=False, unique=True)
    payment_reference = db.Column(db.String(100), nullable=False, unique=True)
    affiliate_id = db.Column(db.Integer, db.ForeignKey("affiliates.id"), nullable=False, index=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey("affiliate_agreements.id"), nullable=False)
    agreement_version = db.Column(db.Integer, nullable=False)
    terms_snapshot = db.Column(db.JSON, nullable=False)
    code = db.Column(db.String(32), nullable=False)
    attribution_source = db.Column(db.String(20), nullable=False)
    target_type = db.Column(db.String(20), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    target_title = db.Column(db.String(300))
    currency = db.Column(db.String(3), nullable=False)
    charged_minor = db.Column(db.Integer, nullable=False)
    commission_minor = db.Column(db.Integer, nullable=False)
    commission_capped = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    bearer = db.Column(db.String(10), nullable=False)
    partner_sale_id = db.Column(db.Integer, db.ForeignKey("partner_sales.id"), nullable=True)

    recognized_at = db.Column(db.DateTime(timezone=True), nullable=False)
    available_at = db.Column(db.DateTime(timezone=True), nullable=False)
    # Mutable review/dispute state (signals are never an accusation: a held
    # conversion waits for a person; nothing is rejected automatically).
    review_status = db.Column(db.String(10), nullable=False, default="clear", server_default="clear")
    flags = db.Column(db.JSON, nullable=False, default=list)
    review_note = db.Column(db.String(1000))
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime(timezone=True))
    dispute_status = db.Column(db.String(10), nullable=False, default="none", server_default="none")
    chargeback_minor = db.Column(db.Integer)          # non-partner sales; partner sales use SaleAdjustment
    chargeback_reference = db.Column(db.String(120))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    affiliate = db.relationship("Affiliate", foreign_keys=[affiliate_id])
    agreement = db.relationship("AffiliateAgreement", foreign_keys=[agreement_id])
    resource_payment = db.relationship("ResourcePayment", foreign_keys=[resource_payment_id])
    partner_sale = db.relationship("PartnerSale", foreign_keys=[partner_sale_id])
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])


# The conversion snapshot is immutable; only review and dispute state move
# (also created by the migration).
CONVERSION_FREEZE_FUNCTION_SQL = """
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
CONVERSION_TRIGGER_SQL = ("CREATE TRIGGER trg_affiliate_conversions_freeze BEFORE UPDATE OR DELETE ON "
                          "affiliate_conversions FOR EACH ROW EXECUTE FUNCTION wsf_affiliate_conversion_freeze();")
db.event.listen(AffiliateConversion.__table__, "after_create",
                db.DDL(CONVERSION_FREEZE_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(AffiliateConversion.__table__, "after_create",
                db.DDL(CONVERSION_TRIGGER_SQL).execute_if(dialect="postgresql"))
