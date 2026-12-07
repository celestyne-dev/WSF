"""Batch D5: discount codes (see DISCOUNT_CODES.md).

A discount never rewrites a price. At checkout start the server takes
the item's current list price, applies one code and writes the result
onto the ResourcePayment, which then carries:

* amount_subunits     what Paystack must report (the discounted amount)
* discount_snapshot   the code and terms as applied (list price, discount,
                      payable, currency, code settings): frozen. Editing
                      or disabling the code later never changes it.

Use is counted through DiscountRedemption rows, one per payment:

  reserved  -> redeemed  (verified payment consumed)
  reserved  -> released  (initialization failed, payment failed or
                          abandoned, reservation expired, cancelled)
  redeemed  -> refunded  (full refund recorded)

A reservation counts toward limits only while it is unexpired AND its
payment is still pending, so a stale row can never block a code. A
refunded redemption still counts unless the code says refunds restore a
use (default: no).

Only WSF Resources, WSF courses and WSF course bundles sold through the
one ResourcePayment pipeline can be discounted. Circle, Lifetime and
partner courses are never discounted (partner promotions stay blocked in
code until a discount-bearing rule is approved, O32).
"""
from app.extensions import db

DISCOUNT_CURRENCIES = ("KES", "USD")
DISCOUNT_KINDS = ("percentage", "fixed")
TARGET_TYPES = ("resource", "course", "bundle")
REDEMPTION_STATUSES = ("reserved", "redeemed", "released", "refunded")


class DiscountCode(db.Model):
    __tablename__ = "discount_codes"
    __table_args__ = (
        db.CheckConstraint("kind IN ('percentage', 'fixed')", name="ck_discount_codes_kind"),
        db.CheckConstraint("status IN ('enabled', 'disabled')", name="ck_discount_codes_status"),
        db.CheckConstraint("scope IN ('all', 'selected')", name="ck_discount_codes_scope"),
        # Percentages are basis points, 1..9999: a code can never make an
        # item free (zero-total orders are not supported, DISCOUNT_CODES.md).
        db.CheckConstraint("kind <> 'percentage' OR (percent_bps BETWEEN 1 AND 9999)",
                           name="ck_discount_codes_percent_range"),
        db.CheckConstraint("kind <> 'fixed' OR fixed_amounts IS NOT NULL", name="ck_discount_codes_fixed_amounts"),
        db.CheckConstraint("max_redemptions IS NULL OR max_redemptions > 0", name="ck_discount_codes_max"),
        db.CheckConstraint("max_per_customer IS NULL OR max_per_customer > 0", name="ck_discount_codes_per_customer"),
        db.CheckConstraint("ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
                           name="ck_discount_codes_window"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Stored upper-case; unique case-insensitively by construction.
    code = db.Column(db.String(40), nullable=False, unique=True)
    label = db.Column(db.String(200), nullable=False)  # internal name for staff
    status = db.Column(db.String(20), nullable=False, default="disabled", server_default="disabled")
    kind = db.Column(db.String(20), nullable=False)
    percent_bps = db.Column(db.Integer, nullable=True)
    # {"KES": minor, "USD": minor}: a fixed code only applies in a currency
    # it has an amount for; a KES amount is never used for a USD purchase.
    fixed_amounts = db.Column(db.JSON, nullable=True)
    # None = KES and USD; otherwise the allowed subset.
    currencies = db.Column(db.JSON, nullable=True)
    scope = db.Column(db.String(20), nullable=False, default="selected", server_default="selected")
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=True)
    max_redemptions = db.Column(db.Integer, nullable=True)
    max_per_customer = db.Column(db.Integer, nullable=True)
    # {"KES": minor, ...}: the list price must be at least this.
    min_purchase = db.Column(db.JSON, nullable=True)
    first_purchase_only = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    restricted_to_accounts = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Approved refund policy, per code. Default: a refund does NOT give
    # the use back.
    refund_restores_use = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    targets = db.relationship("DiscountCodeTarget", cascade="all, delete-orphan", passive_deletes=True)
    accounts = db.relationship("DiscountCodeAccount", cascade="all, delete-orphan", passive_deletes=True)

    @property
    def requires_account(self):
        """Restrictions a guest checkout can't prove (DISCOUNT_CODES.md, D5.5):
        such codes are for signed-in, verified customers only."""
        return bool(self.first_purchase_only or self.restricted_to_accounts or self.max_per_customer)


class DiscountCodeTarget(db.Model):
    __tablename__ = "discount_code_targets"
    __table_args__ = (
        db.UniqueConstraint("discount_code_id", "target_type", "target_id", name="uq_discount_code_targets"),
        db.CheckConstraint("target_type IN ('resource', 'course', 'bundle')", name="ck_discount_code_targets_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    discount_code_id = db.Column(db.Integer, db.ForeignKey("discount_codes.id", ondelete="CASCADE"), nullable=False,
                                 index=True)
    target_type = db.Column(db.String(20), nullable=False)
    # resources.id / learning_programs.id / course_bundles.id (no FK: three
    # tables; a deleted target simply never matches).
    target_id = db.Column(db.Integer, nullable=False)


class DiscountCodeAccount(db.Model):
    """Account-specific eligibility. Deleted with the account (CASCADE):
    it is an eligibility list, not a financial record."""
    __tablename__ = "discount_code_accounts"
    __table_args__ = (db.UniqueConstraint("discount_code_id", "user_id", name="uq_discount_code_accounts"),)

    id = db.Column(db.Integer, primary_key=True)
    discount_code_id = db.Column(db.Integer, db.ForeignKey("discount_codes.id", ondelete="CASCADE"), nullable=False,
                                 index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


class DiscountRedemption(db.Model):
    __tablename__ = "discount_redemptions"
    __table_args__ = (
        db.CheckConstraint("status IN ('reserved', 'redeemed', 'released', 'refunded')",
                           name="ck_discount_redemptions_status"),
        db.CheckConstraint("discount_minor > 0 AND charged_minor > 0 AND list_minor = discount_minor + charged_minor",
                           name="ck_discount_redemptions_amounts"),
        db.CheckConstraint("currency IN ('KES', 'USD')", name="ck_discount_redemptions_currency"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # RESTRICT: a code with redemptions is disabled, never deleted.
    discount_code_id = db.Column(db.Integer, db.ForeignKey("discount_codes.id"), nullable=False, index=True)
    resource_payment_id = db.Column(db.Integer, db.ForeignKey("resource_payments.id"), nullable=False, unique=True)
    # Financial record: detached (SET NULL) on account deletion, never deleted.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = db.Column(db.String(20), nullable=False, default="reserved", index=True)
    release_reason = db.Column(db.String(40), nullable=True)
    currency = db.Column(db.String(3), nullable=False)
    list_minor = db.Column(db.BigInteger, nullable=False)
    discount_minor = db.Column(db.BigInteger, nullable=False)
    charged_minor = db.Column(db.BigInteger, nullable=False)
    reserved_until = db.Column(db.DateTime(timezone=True), nullable=False)
    # Verified after its reservation had expired: honoured (the customer
    # paid the discounted amount) and flagged for staff.
    redeemed_late = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    redeemed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    released_at = db.Column(db.DateTime(timezone=True), nullable=True)
    refunded_at = db.Column(db.DateTime(timezone=True), nullable=True)

    discount_code = db.relationship("DiscountCode")
    payment = db.relationship("ResourcePayment")
