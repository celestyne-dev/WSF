"""Batch D1b/D1c (simplified): partner and affiliate financial records.

All amounts are INTEGER minor units of the row's own currency (KES cents,
USD cents). KES and USD are never added together anywhere.

- PartnerSale: one immutable financial snapshot per verified payment of a
  partner program: the agreement version and terms used, list price,
  discount, amount charged, the partner/WSF split. Only the reconciliation
  status columns (fee, tax, dispute) and `settled_minor` can change.
- SaleAdjustment: a recorded refund or chargeback amount (append-only).
- Settlement: one manual payment to (or recovery from) a partner or
  affiliate, recorded once with its external reference. Append-only.

There is no internal ledger. What a party has earned is DERIVED from the
sale (or conversion) snapshot and its refunds/chargebacks; `settled_minor`
on each record is how much of it has been settled. Outstanding =
earned - settled; a negative figure is an amount to recover.
"""
from app.extensions import db


def _check(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


PARTY_TYPES = ("partner", "affiliate")
RECON_STATUSES = ("not_deducted", "unknown", "reconciled")
DISPUTE_STATUSES = ("none", "open", "won", "lost")
SETTLEMENT_KINDS = ("settlement", "recovery")
ADJUSTMENT_KINDS = ("refund", "chargeback")


class PartnerSale(db.Model):
    __tablename__ = "partner_sales"
    __table_args__ = (
        db.CheckConstraint(_check("fee_status", RECON_STATUSES), name="ck_partner_sales_fee_status"),
        db.CheckConstraint(_check("tax_status", RECON_STATUSES), name="ck_partner_sales_tax_status"),
        db.CheckConstraint(_check("dispute_status", DISPUTE_STATUSES), name="ck_partner_sales_dispute_status"),
        db.CheckConstraint("list_price_minor >= 0 AND discount_minor >= 0 AND charged_minor > 0",
                           name="ck_partner_sales_amounts"),
        db.CheckConstraint("charged_minor = list_price_minor - discount_minor", name="ck_partner_sales_charged"),
        db.CheckConstraint("partner_share_minor >= 0 AND wsf_share_minor >= 0 AND affiliate_commission_minor >= 0 "
                           "AND partner_share_minor + wsf_share_minor + affiliate_commission_minor = charged_minor",
                           name="ck_partner_sales_split"),
        db.CheckConstraint("fee_minor IS NULL OR (fee_minor >= 0 AND fee_minor <= charged_minor)",
                           name="ck_partner_sales_fee"),
        db.CheckConstraint("tax_minor IS NULL OR (tax_minor >= 0 AND tax_minor <= charged_minor)",
                           name="ck_partner_sales_tax"),
        db.CheckConstraint("settled_minor >= 0 AND settled_minor <= charged_minor", name="ck_partner_sales_settled"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # The verified payment this sale was recognised from. Unique: a payment
    # found by both the webhook and direct verification is recognised once.
    resource_payment_id = db.Column(db.Integer, db.ForeignKey("resource_payments.id"), nullable=False, unique=True)
    payment_reference = db.Column(db.String(100), nullable=False, unique=True)
    partner_id = db.Column(db.Integer, db.ForeignKey("partner_profiles.id"), nullable=False, index=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey("partner_agreements.id"), nullable=False, index=True)
    agreement_version = db.Column(db.Integer, nullable=False)
    terms_snapshot = db.Column(db.JSON, nullable=False)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id"), nullable=False, index=True)
    currency = db.Column(db.String(3), nullable=False)
    list_price_minor = db.Column(db.Integer, nullable=False)
    discount_minor = db.Column(db.Integer, nullable=False, default=0)
    charged_minor = db.Column(db.Integer, nullable=False)
    # Split of the amount charged at recognition, BEFORE any deduction still
    # to be reconciled (a reconciled fee/tax lowers the derived earnings).
    # partner + wsf + affiliate commission = charged, always.
    partner_share_minor = db.Column(db.Integer, nullable=False)
    wsf_share_minor = db.Column(db.Integer, nullable=False)
    affiliate_commission_minor = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    affiliate_commission_bearer = db.Column(db.String(20))  # from the agreement snapshot when a commission exists

    # Reconciliation state (the only mutable columns, see trigger).
    fee_status = db.Column(db.String(20), nullable=False)
    fee_minor = db.Column(db.Integer)
    tax_status = db.Column(db.String(20), nullable=False)
    tax_minor = db.Column(db.Integer)
    dispute_status = db.Column(db.String(10), nullable=False, default="none", server_default="none")
    # How much of the partner's earnings on this sale has been settled
    # manually (Settlement rows hold the evidence). A refund after
    # settlement leaves earnings below this figure: a recovery is due.
    settled_minor = db.Column(db.BigInteger, nullable=False, default=0, server_default="0")

    recognized_at = db.Column(db.DateTime(timezone=True), nullable=False)  # payment paid_at (UTC)
    available_at = db.Column(db.DateTime(timezone=True), nullable=False)   # recognized_at + holding period
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    partner = db.relationship("PartnerProfile", foreign_keys=[partner_id])
    agreement = db.relationship("PartnerAgreement", foreign_keys=[agreement_id])
    learning_program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])
    resource_payment = db.relationship("ResourcePayment", foreign_keys=[resource_payment_id])


class SaleAdjustment(db.Model):
    """A refund or chargeback recorded against a sale (money returned to
    the customer outside WSF, e.g. in the Paystack dashboard). Append-only."""

    __tablename__ = "sale_adjustments"
    __table_args__ = (
        db.CheckConstraint(_check("kind", ADJUSTMENT_KINDS), name="ck_sale_adjustments_kind"),
        db.CheckConstraint("amount_minor > 0", name="ck_sale_adjustments_amount"),
        db.UniqueConstraint("sale_id", "kind", "external_reference", name="uq_sale_adjustments_reference"),
    )

    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("partner_sales.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    amount_minor = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(3), nullable=False)
    external_reference = db.Column(db.String(120), nullable=False)  # provider refund/dispute id or staff reference
    reason = db.Column(db.String(500))
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    sale = db.relationship("PartnerSale", foreign_keys=[sale_id], backref="adjustments")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])


# --- database protections (also created by the migration) ----------------------------------------

APPEND_ONLY_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_append_only() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE'
     AND (to_jsonb(NEW) - 'created_by_id' - 'recorded_by_id') = (to_jsonb(OLD) - 'created_by_id' - 'recorded_by_id')
  THEN
    RETURN NEW;  -- only an account-deletion SET NULL of the actor column
  END IF;
  RAISE EXCEPTION USING MESSAGE = TG_TABLE_NAME || ' is append-only: record a new entry instead';
END;
$$ LANGUAGE plpgsql;
"""

SALE_FREEZE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_partner_sale_freeze() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION USING MESSAGE = 'partner sales cannot be deleted';
  END IF;
  IF (to_jsonb(NEW) - 'fee_status' - 'fee_minor' - 'tax_status' - 'tax_minor' - 'dispute_status'
      - 'settled_minor' - 'updated_at')
     IS DISTINCT FROM
     (to_jsonb(OLD) - 'fee_status' - 'fee_minor' - 'tax_status' - 'tax_minor' - 'dispute_status'
      - 'settled_minor' - 'updated_at')
  THEN
    RAISE EXCEPTION USING MESSAGE = 'partner sale snapshots are immutable (sale ' || OLD.id || ')';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""

TRIGGERS_SQL = (
    "CREATE TRIGGER trg_sale_adjustments_append_only BEFORE UPDATE OR DELETE ON sale_adjustments "
    "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();",
    "CREATE TRIGGER trg_partner_sales_freeze BEFORE UPDATE OR DELETE ON partner_sales "
    "FOR EACH ROW EXECUTE FUNCTION wsf_partner_sale_freeze();",
)

db.event.listen(PartnerSale.__table__, "after_create",
                db.DDL(SALE_FREEZE_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(PartnerSale.__table__, "after_create", db.DDL(TRIGGERS_SQL[1]).execute_if(dialect="postgresql"))
db.event.listen(SaleAdjustment.__table__, "after_create",
                db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(SaleAdjustment.__table__, "after_create", db.DDL(TRIGGERS_SQL[0]).execute_if(dialect="postgresql"))


# --- D1c (simplified): manual settlement records ----------------------------------------------------

class Settlement(db.Model):
    """A payment made OUTSIDE WSF (bank transfer, M-Pesa …) to a partner or
    affiliate ("settlement"), or money received back from one
    ("recovery"), recorded once by finance staff. The amount is computed by
    the server from the records it settles; `items` freezes exactly which
    sales/conversions it covered and how much of each. Append-only: a
    mistake is corrected outside WSF and recorded as a new entry. No account
    numbers or credentials are stored: only the external reference."""

    __tablename__ = "settlements"
    __table_args__ = (
        db.CheckConstraint(_check("kind", SETTLEMENT_KINDS), name="ck_settlements_kind"),
        db.CheckConstraint(_check("party_type", PARTY_TYPES), name="ck_settlements_party_type"),
        db.CheckConstraint("amount_minor > 0", name="ck_settlements_amount"),
        # The same external payment can never be recorded twice.
        db.UniqueConstraint("currency", "external_reference", name="uq_settlements_external_reference"),
        db.Index("ix_settlements_party", "party_type", "party_id", "currency"),
    )

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False)
    party_type = db.Column(db.String(20), nullable=False)
    party_id = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(3), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    external_reference = db.Column(db.String(120), nullable=False)
    paid_on = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(60))  # free text, e.g. "Bank transfer" — never account details
    note = db.Column(db.String(1000))
    # [{"type": "partner_sale"|"affiliate_conversion", "id": n, "amountMinor": signed}]
    items = db.Column(db.JSON, nullable=False)
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])


SETTLEMENT_TRIGGER_SQL = ("CREATE TRIGGER trg_settlements_append_only BEFORE UPDATE OR DELETE ON settlements "
                          "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")
db.event.listen(Settlement.__table__, "after_create", db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(Settlement.__table__, "after_create", db.DDL(SETTLEMENT_TRIGGER_SQL).execute_if(dialect="postgresql"))


# D3a: partner programme review history is append-only too (UPDATE refused;
# a draft programme's deletion still cascades its history away).
REVIEW_TRIGGER_SQL = ("CREATE TRIGGER trg_learning_program_reviews_append_only BEFORE UPDATE ON "
                      "learning_program_reviews FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")


def _review_table():
    from app.models.partners import LearningProgramReview

    return LearningProgramReview.__table__


db.event.listen(_review_table(), "after_create", db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(_review_table(), "after_create", db.DDL(REVIEW_TRIGGER_SQL).execute_if(dialect="postgresql"))
