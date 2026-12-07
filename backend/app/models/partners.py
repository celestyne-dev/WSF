"""Batch D (LE 9/10/11): commercial learning partners and their agreements.

An Organization (app/models/people.py) is a PUBLIC profile and grants
nothing. A PartnerProfile marks that WSF has an approved commercial
learning relationship with that Organization. Partner rights come only
from a PartnerProfile in an allowed status, a PartnerMember row for the
user, and (for anything financial) an ACTIVE PartnerAgreement.

Agreements are versioned. A version's commercial terms can be edited only
while it is a draft; once approved they are frozen (service check plus a
database trigger, see migration). Amending terms means a new version.
Every sale stores the agreement id, version and a JSON snapshot of the
terms it was calculated with (app/models/finance.py), so a later version
never changes a past transaction.

No bank account numbers or other payout credentials are stored here: only
a free-text payout terms note, contact details and references.
"""
from app.extensions import db


def _check(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


PARTNERSHIP_MODELS = ("external_listing", "hosted", "co_created", "sponsored")

# inquiry -> applied -> under_review -> approved -> active <-> suspended ->
# terminated -> archived. "approved" = accepted, not yet trading.
PARTNER_STATUSES = ("inquiry", "applied", "under_review", "approved", "active", "suspended", "terminated", "archived")
PARTNER_STATUS_TRANSITIONS = {
    "inquiry": ("applied", "under_review", "archived"),
    "applied": ("under_review", "archived"),
    "under_review": ("approved", "archived"),
    "approved": ("active", "suspended", "terminated", "archived"),
    "active": ("suspended", "terminated"),
    "suspended": ("active", "terminated"),
    "terminated": ("archived",),
    "archived": (),
}

# Organization-scoped partner roles (D3). None of them is a global role.
PARTNER_MEMBER_ROLES = ("owner", "content_editor", "finance_viewer", "reporting_viewer")

AGREEMENT_STATUSES = ("draft", "approved", "active", "suspended", "superseded", "terminated")
LIABILITY_RULES = ("pro_rata", "wsf", "partner")
AFFILIATE_BEARERS = ("wsf", "partner", "shared")
# Deductions an agreement may list. Only these can ever reduce partner
# earnings, and only by actual recorded amounts (never an estimate).
AGREEMENT_DEDUCTIONS = ("processing_fee", "tax")
# How the partner's share reaches them. "manual": WSF pays it outside WSF
# and records a Settlement. "paystack_split": Paystack would settle it at
# payment time through the partner's subaccount; NOT available until WSF's
# Paystack account is confirmed for it (the service refuses it today).
SETTLEMENT_METHODS = ("manual", "paystack_split")
BPS_TOTAL = 10000  # basis points: 10000 = 100 %

# Columns frozen once an agreement leaves "draft" (enforced by trigger too).
AGREEMENT_LOCKED_COLUMNS = (
    "partner_id", "reference", "version", "partnership_model", "effective_from", "effective_to", "currencies",
    "partner_share_bps", "wsf_share_bps", "deductions", "refund_responsibility", "chargeback_responsibility",
    "affiliate_commission_bearer", "payout_terms", "minimum_payout", "holding_days", "certificate_eligible",
    "circle_eligible", "lifetime_eligible", "affiliate_eligible", "bundle_eligible", "sponsorship_terms",
    "purchasing_arrangement", "support_contact", "refund_terms_url", "certificate_issuer",
    "settlement_method", "paystack_subaccount_code",
)


class PartnerProfile(db.Model):
    __tablename__ = "partner_profiles"
    __table_args__ = (
        db.CheckConstraint(_check("status", PARTNER_STATUSES), name="ck_partner_profiles_status"),
        db.CheckConstraint(_check("partnership_model", PARTNERSHIP_MODELS), name="ck_partner_profiles_model"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # One commercial profile per Organization. RESTRICT: an Organization
    # with commercial history can't be hard-deleted.
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False, unique=True)
    partnership_inquiry_id = db.Column(db.Integer, db.ForeignKey("partnership_inquiries.id", ondelete="SET NULL"),
                                       nullable=True)
    partnership_model = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="inquiry", server_default="inquiry")
    status_reason = db.Column(db.String(500))
    status_changed_at = db.Column(db.DateTime(timezone=True))

    primary_contact_name = db.Column(db.String(200))
    primary_contact_email = db.Column(db.String(255))
    primary_contact_phone = db.Column(db.String(50))
    business_email = db.Column(db.String(255))
    business_phone = db.Column(db.String(50))
    business_address = db.Column(db.Text)
    internal_notes = db.Column(db.Text)

    effective_from = db.Column(db.Date)
    effective_to = db.Column(db.Date)
    currencies = db.Column(db.JSON, nullable=False, default=list)  # subset of the enabled checkout currencies
    # Staff switches; neither grants anything without an active agreement.
    financially_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    payout_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    organization = db.relationship("Organization", foreign_keys=[organization_id])
    partnership_inquiry = db.relationship("PartnershipInquiry", foreign_keys=[partnership_inquiry_id])
    updated_by = db.relationship("User", foreign_keys=[updated_by_id])
    members = db.relationship("PartnerMember", back_populates="partner", cascade="all, delete-orphan")
    agreements = db.relationship("PartnerAgreement", back_populates="partner", order_by="PartnerAgreement.id")


class PartnerMember(db.Model):
    """A user's role inside ONE partner organization. A user may belong to
    several partners; every partner request checks the membership for the
    partner it targets (app/services/partner_access.py)."""

    __tablename__ = "partner_members"
    __table_args__ = (
        db.CheckConstraint(_check("role", PARTNER_MEMBER_ROLES), name="ck_partner_members_role"),
        db.UniqueConstraint("partner_id", "user_id", name="uq_partner_members_partner_user"),
    )

    id = db.Column(db.Integer, primary_key=True)
    partner_id = db.Column(db.Integer, db.ForeignKey("partner_profiles.id", ondelete="CASCADE"), nullable=False,
                           index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(30), nullable=False)
    added_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    partner = db.relationship("PartnerProfile", back_populates="members")
    user = db.relationship("User", foreign_keys=[user_id])


partner_agreement_programs = db.Table(
    "partner_agreement_programs",
    db.Column("agreement_id", db.Integer, db.ForeignKey("partner_agreements.id", ondelete="CASCADE"),
              primary_key=True),
    db.Column("learning_program_id", db.Integer, db.ForeignKey("learning_programs.id"), primary_key=True),
)


class PartnerAgreement(db.Model):
    __tablename__ = "partner_agreements"
    __table_args__ = (
        db.CheckConstraint(_check("status", AGREEMENT_STATUSES), name="ck_partner_agreements_status"),
        db.CheckConstraint(_check("partnership_model", PARTNERSHIP_MODELS), name="ck_partner_agreements_model"),
        db.CheckConstraint("version >= 1", name="ck_partner_agreements_version"),
        db.CheckConstraint("partner_share_bps IS NULL OR (partner_share_bps BETWEEN 0 AND 10000)",
                           name="ck_partner_agreements_partner_bps"),
        db.CheckConstraint(
            "(partner_share_bps IS NULL AND wsf_share_bps IS NULL) OR (partner_share_bps + wsf_share_bps = 10000)",
            name="ck_partner_agreements_shares_sum"),
        db.CheckConstraint("holding_days IS NULL OR holding_days BETWEEN 0 AND 365",
                           name="ck_partner_agreements_holding_days"),
        db.CheckConstraint("effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
                           name="ck_partner_agreements_dates"),
        db.CheckConstraint("refund_responsibility IS NULL OR " + _check("refund_responsibility", LIABILITY_RULES),
                           name="ck_partner_agreements_refund_rule"),
        db.CheckConstraint("chargeback_responsibility IS NULL OR "
                           + _check("chargeback_responsibility", LIABILITY_RULES),
                           name="ck_partner_agreements_chargeback_rule"),
        db.CheckConstraint("affiliate_commission_bearer IS NULL OR "
                           + _check("affiliate_commission_bearer", AFFILIATE_BEARERS),
                           name="ck_partner_agreements_affiliate_bearer"),
        db.CheckConstraint(_check("settlement_method", SETTLEMENT_METHODS), name="ck_partner_agreements_settlement"),
        db.UniqueConstraint("partner_id", "reference", "version", name="uq_partner_agreements_ref_version"),
        # At most one ACTIVE version per agreement reference.
        db.Index("uq_partner_agreements_active_reference", "partner_id", "reference", unique=True,
                 postgresql_where=db.text("status = 'active'")),
    )

    id = db.Column(db.Integer, primary_key=True)
    partner_id = db.Column(db.Integer, db.ForeignKey("partner_profiles.id"), nullable=False, index=True)
    reference = db.Column(db.String(60), nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    supersedes_id = db.Column(db.Integer, db.ForeignKey("partner_agreements.id"), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="draft", server_default="draft")
    partnership_model = db.Column(db.String(30), nullable=False)
    effective_from = db.Column(db.Date)
    effective_to = db.Column(db.Date)
    currencies = db.Column(db.JSON, nullable=False, default=list)

    # Revenue share in basis points; both NULL until configured. No default
    # percentage exists anywhere (owner decision O7).
    partner_share_bps = db.Column(db.Integer)
    wsf_share_bps = db.Column(db.Integer)
    deductions = db.Column(db.JSON, nullable=False, default=list)  # subset of AGREEMENT_DEDUCTIONS
    refund_responsibility = db.Column(db.String(20))
    chargeback_responsibility = db.Column(db.String(20))
    affiliate_commission_bearer = db.Column(db.String(20))
    payout_terms = db.Column(db.Text)
    minimum_payout = db.Column(db.JSON, nullable=False, default=dict)  # {"KES": minor, "USD": minor}
    holding_days = db.Column(db.Integer)
    settlement_method = db.Column(db.String(20), nullable=False, default="manual", server_default="manual")
    # Optional reference only (e.g. "ACCT_xxxx" from the Paystack Dashboard).
    # Never a bank account number or credential.
    paystack_subaccount_code = db.Column(db.String(60))

    # Default to the safest, excluded state (owner decisions O8, O22).
    certificate_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    circle_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    lifetime_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    affiliate_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    bundle_eligible = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    sponsorship_terms = db.Column(db.Text)

    # Checkout disclosures (D2.9): administrator-entered text, never invented.
    purchasing_arrangement = db.Column(db.Text)
    support_contact = db.Column(db.String(300))
    refund_terms_url = db.Column(db.String(500))
    certificate_issuer = db.Column(db.String(200))

    internal_notes = db.Column(db.Text)
    status_reason = db.Column(db.String(500))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = db.Column(db.DateTime(timezone=True))
    activated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    activated_at = db.Column(db.DateTime(timezone=True))
    ended_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    partner = db.relationship("PartnerProfile", back_populates="agreements")
    supersedes = db.relationship("PartnerAgreement", remote_side=[id])
    programs = db.relationship("LearningProgram", secondary=partner_agreement_programs, order_by="LearningProgram.id")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])
    activated_by = db.relationship("User", foreign_keys=[activated_by_id])


# Database-level freeze of approved terms. Created for tests through the
# table's after_create event and for real databases by the migration.
AGREEMENT_FREEZE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION wsf_partner_agreement_freeze() RETURNS trigger AS $$
BEGIN
  IF OLD.status <> 'draft' AND (
""" + "\n    OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" if c not in ("currencies", "deductions", "minimum_payout")
                     else f"NEW.{c}::text IS DISTINCT FROM OLD.{c}::text" for c in AGREEMENT_LOCKED_COLUMNS) + """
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
AGREEMENT_FREEZE_TRIGGER_SQL = (
    "CREATE TRIGGER trg_partner_agreement_freeze BEFORE UPDATE ON partner_agreements "
    "FOR EACH ROW EXECUTE FUNCTION wsf_partner_agreement_freeze();"
)

db.event.listen(PartnerAgreement.__table__, "after_create",
                db.DDL(AGREEMENT_FREEZE_FUNCTION_SQL).execute_if(dialect="postgresql"))
db.event.listen(PartnerAgreement.__table__, "after_create",
                db.DDL(AGREEMENT_FREEZE_TRIGGER_SQL).execute_if(dialect="postgresql"))


# --- D3a: partner programme review history -------------------------------------------------------

PROGRAM_REVIEW_STATUSES = ("draft", "submitted", "changes_requested", "approved", "published")
PROGRAM_REVIEW_ACTIONS = ("created", "submitted", "withdrawn", "changes_requested", "approved", "published",
                          "reopened")


class LearningProgramReview(db.Model):
    """Append-only history of a partner programme's review (who, when,
    which content version, notes). Never edited; the DB refuses it."""
    __tablename__ = "learning_program_reviews"
    __table_args__ = (
        db.CheckConstraint("action IN ('" + "','".join(PROGRAM_REVIEW_ACTIONS) + "')",
                           name="ck_learning_program_reviews_action"),
    )

    id = db.Column(db.Integer, primary_key=True)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"),
                                    nullable=False, index=True)
    partner_id = db.Column(db.Integer, db.ForeignKey("partner_profiles.id"), nullable=True, index=True)
    action = db.Column(db.String(30), nullable=False)
    content_hash = db.Column(db.String(64), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    created_by = db.relationship("User", foreign_keys=[created_by_id])
