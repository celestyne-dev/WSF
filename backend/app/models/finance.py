"""Batch D1b/D1c: partner (and later affiliate) financial records.

All amounts are INTEGER minor units of the row's own currency (KES cents,
USD cents). KES and USD are never added together anywhere.

- PartnerSale: one immutable financial snapshot per verified payment of a
  partner program: the agreement version and terms used, list price,
  discount, amount charged, the partner/WSF split. Only the
  reconciliation status columns (fee, tax, dispute) can change later.
- SaleAdjustment: a recorded refund or chargeback amount (append-only).
- LedgerEntry: the append-only ledger. `amount_minor` is the change to the
  party's outstanding payable balance; `reserved_minor` the change to the
  amount reserved for payouts. Balances are always derived from these
  rows, never stored. Mistakes are corrected with linked reversal or
  adjustment entries; UPDATE and DELETE are refused by a trigger (the one
  exception: an account-deletion SET NULL of `created_by_id`).
"""
from app.extensions import db


def _check(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


PARTY_TYPES = ("partner", "affiliate")
RECON_STATUSES = ("not_deducted", "unknown", "reconciled")
DISPUTE_STATUSES = ("none", "open", "won", "lost")
LEDGER_ENTRY_TYPES = (
    "sale_allocation",        # partner share of a verified sale
    "fee_adjustment",         # actual processing fee reconciled (agreement deducts fees)
    "tax_adjustment",         # tax amount reconciled by staff (agreement deducts tax)
    "refund_adjustment",      # full or partial refund
    "chargeback_adjustment",  # chargeback opened
    "chargeback_reversal",    # chargeback won
    "manual_adjustment",      # approved correction
    "adjustment_reversal",    # reverses one manual adjustment
    "commission_allocation",  # affiliate commission (D6a)
    "commission_reversal",    # affiliate commission withdrawn after staff review (D6a)
    "payout_reserved",        # payout approved: amount set aside
    "payout_released",        # payout cancelled or failed: reservation returned
    "payout_completed",       # payout paid outside WSF: balance and reservation reduced
)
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
    # to be reconciled (fee/tax adjustments are later ledger entries).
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


class LedgerEntry(db.Model):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        db.CheckConstraint(_check("party_type", PARTY_TYPES), name="ck_ledger_entries_party_type"),
        db.CheckConstraint(_check("entry_type", LEDGER_ENTRY_TYPES), name="ck_ledger_entries_type"),
        db.CheckConstraint("amount_minor <> 0 OR reserved_minor <> 0", name="ck_ledger_entries_nonzero"),
        db.Index("ix_ledger_entries_party", "party_type", "party_id", "currency"),
    )

    id = db.Column(db.Integer, primary_key=True)
    party_type = db.Column(db.String(20), nullable=False)
    party_id = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(3), nullable=False)
    entry_type = db.Column(db.String(30), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False, default=0)
    reserved_minor = db.Column(db.BigInteger, nullable=False, default=0)

    sale_id = db.Column(db.Integer, db.ForeignKey("partner_sales.id"), nullable=True, index=True)
    adjustment_id = db.Column(db.Integer, db.ForeignKey("sale_adjustments.id"), nullable=True)
    payout_id = db.Column(db.Integer, db.ForeignKey("payouts.id", name="fk_ledger_entries_payout_id"), nullable=True,
                          index=True)
    # D6a: the affiliate conversion an affiliate entry belongs to.
    affiliate_conversion_id = db.Column(db.Integer, db.ForeignKey("affiliate_conversions.id"), nullable=True,
                                        index=True)
    source_reference = db.Column(db.String(120))  # payment reference, refund id, payout reference …
    reverses_entry_id = db.Column(db.Integer, db.ForeignKey("ledger_entries.id"), nullable=True, unique=True)
    # Unique: the same event (webhook + verification, a double click) can
    # never post twice.
    idempotency_key = db.Column(db.String(160), nullable=False, unique=True)
    memo = db.Column(db.String(500))
    source = db.Column(db.String(20), nullable=False, default="system")  # system | staff
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # Accounting date = posting time (UTC). Entries are never back-dated, so a
    # finalized statement period can never gain new entries.
    effective_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    sale = db.relationship("PartnerSale", foreign_keys=[sale_id])
    adjustment = db.relationship("SaleAdjustment", foreign_keys=[adjustment_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])


# --- database protections (also created by the migration) ----------------------------------------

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

TRIGGERS_SQL = (
    "CREATE TRIGGER trg_ledger_entries_append_only BEFORE UPDATE OR DELETE ON ledger_entries "
    "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();",
    "CREATE TRIGGER trg_sale_adjustments_append_only BEFORE UPDATE OR DELETE ON sale_adjustments "
    "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();",
    "CREATE TRIGGER trg_partner_sales_freeze BEFORE UPDATE OR DELETE ON partner_sales "
    "FOR EACH ROW EXECUTE FUNCTION wsf_partner_sale_freeze();",
)

db.event.listen(PartnerSale.__table__, "after_create",
                db.DDL(SALE_FREEZE_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(PartnerSale.__table__, "after_create", db.DDL(TRIGGERS_SQL[2]).execute_if(dialect="postgresql"))
db.event.listen(SaleAdjustment.__table__, "after_create",
                db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(SaleAdjustment.__table__, "after_create", db.DDL(TRIGGERS_SQL[1]).execute_if(dialect="postgresql"))
db.event.listen(LedgerEntry.__table__, "after_create",
                db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(LedgerEntry.__table__, "after_create", db.DDL(TRIGGERS_SQL[0]).execute_if(dialect="postgresql"))


# --- D1c: manual payouts and statements ---------------------------------------------------------

PAYOUT_STATUSES = ("proposed", "approved", "completed", "rejected", "cancelled", "failed")
PAYOUT_OPEN = ("proposed", "approved")


class Payout(db.Model):
    """A payout made OUTSIDE WSF (bank transfer, M-Pesa …) and recorded
    here. Proposed -> approved (amount reserved in the ledger) -> completed
    (needs the external payment reference and a confirmation) or
    cancelled/failed (reservation released). Rejected = never approved.
    No account numbers or credentials are stored: only references."""

    __tablename__ = "payouts"
    __table_args__ = (
        db.CheckConstraint(_check("status", PAYOUT_STATUSES), name="ck_payouts_status"),
        db.CheckConstraint(_check("party_type", PARTY_TYPES), name="ck_payouts_party_type"),
        db.CheckConstraint("amount_minor > 0", name="ck_payouts_amount"),
        db.CheckConstraint("status <> 'completed' OR (external_reference IS NOT NULL AND paid_on IS NOT NULL)",
                           name="ck_payouts_completion_evidence"),
        # One open proposal per party and currency: concurrent requests can't
        # reserve the same earnings twice.
        db.Index("uq_payouts_one_open", "party_type", "party_id", "currency", unique=True,
                 postgresql_where=db.text("status IN ('proposed', 'approved')")),
        # The same external payment can't be recorded against two payouts.
        db.Index("uq_payouts_external_reference", "currency", "external_reference", unique=True,
                 postgresql_where=db.text("external_reference IS NOT NULL")),
    )

    id = db.Column(db.Integer, primary_key=True)
    party_type = db.Column(db.String(20), nullable=False)
    party_id = db.Column(db.Integer, nullable=False, index=True)
    currency = db.Column(db.String(3), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="proposed")
    period_label = db.Column(db.String(20))  # e.g. "2026-11" (the month the payout covers), informational
    note = db.Column(db.String(1000))
    eligible_at_proposal_minor = db.Column(db.BigInteger, nullable=False)

    proposed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    proposed_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = db.Column(db.DateTime(timezone=True))
    completed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    completed_at = db.Column(db.DateTime(timezone=True))
    closed_reason = db.Column(db.String(500))  # rejection / cancellation / failure reason

    payment_method = db.Column(db.String(60))  # free text, e.g. "Bank transfer" — never account details
    external_reference = db.Column(db.String(120))
    paid_on = db.Column(db.Date)
    reconciled_at = db.Column(db.DateTime(timezone=True))
    reconciled_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reconciliation_note = db.Column(db.String(1000))

    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    proposed_by = db.relationship("User", foreign_keys=[proposed_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])
    completed_by = db.relationship("User", foreign_keys=[completed_by_id])
    reconciled_by = db.relationship("User", foreign_keys=[reconciled_by_id])


class FinancialStatement(db.Model):
    """A FINALIZED monthly statement: the full computed statement stored as
    a snapshot, so it reads exactly the same forever. Previews are computed
    live and never stored. Append-only (trigger)."""

    __tablename__ = "financial_statements"
    __table_args__ = (
        db.CheckConstraint(_check("party_type", PARTY_TYPES), name="ck_financial_statements_party_type"),
        db.UniqueConstraint("party_type", "party_id", "currency", "period", name="uq_financial_statements_period"),
    )

    id = db.Column(db.Integer, primary_key=True)
    party_type = db.Column(db.String(20), nullable=False)
    party_id = db.Column(db.Integer, nullable=False, index=True)
    currency = db.Column(db.String(3), nullable=False)
    period = db.Column(db.String(7), nullable=False)  # "YYYY-MM" in `timezone`
    timezone = db.Column(db.String(60), nullable=False)
    period_start_utc = db.Column(db.DateTime(timezone=True), nullable=False)
    period_end_utc = db.Column(db.DateTime(timezone=True), nullable=False)
    snapshot = db.Column(db.JSON, nullable=False)
    finalized_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    finalized_by = db.relationship("User", foreign_keys=[finalized_by_id])


STATEMENT_TRIGGER_SQL = ("CREATE TRIGGER trg_financial_statements_append_only BEFORE UPDATE OR DELETE ON "
                         "financial_statements FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")
db.event.listen(FinancialStatement.__table__, "after_create",
                db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(FinancialStatement.__table__, "after_create",
                db.DDL(STATEMENT_TRIGGER_SQL).execute_if(dialect="postgresql"))


# D3a: partner programme review history is append-only too (UPDATE refused;
# a draft programme's deletion still cascades its history away).
REVIEW_TRIGGER_SQL = ("CREATE TRIGGER trg_learning_program_reviews_append_only BEFORE UPDATE ON "
                      "learning_program_reviews FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")


def _review_table():
    from app.models.partners import LearningProgramReview

    return LearningProgramReview.__table__


db.event.listen(_review_table(), "after_create", db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(_review_table(), "after_create", db.DDL(REVIEW_TRIGGER_SQL).execute_if(dialect="postgresql"))
