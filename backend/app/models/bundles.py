"""Batch D4: course bundles.

A bundle is a Shop Product (purchase destination "bundle") that grants
access to several learning programmes for one payment. It is NOT a second
shop or checkout: it is sold through the existing ResourcePayment /
ResourcePurchase pipeline (a third purchase target beside a Resource and a
single programme), with the same verification, webhook, idempotency, guest
checkout, recovery and receipts.

* CourseBundle            the bundle's commercial configuration (one per
                          Product): access terms, disclosures, availability
                          window, checkout mode.
* CourseBundleProgram     the CURRENT contents (ordered, no duplicates).
* CourseBundlePrice       one price per currency (KES / USD), integer minor
                          units. Never converted between currencies.
* BundleGrant             what one purchase was sold: written once, from the
                          contents snapshotted when checkout STARTED, and
                          never updated (database trigger). Editing a bundle
                          later never changes an existing purchase.
* PurchasePartialRefund   a partial refund recorded against a purchase.
                          Append-only. It does not change access (see
                          COURSE_BUNDLES.md).

Entitlement: a programme is unlocked by an ACTIVE purchase that is either
the programme itself or a bundle with a grant for it. Each grant is an
independent source, so refunding one bundle never removes access another
bundle, a direct purchase, Lifetime or Circle still gives.
"""
from app.extensions import db

BUNDLE_CURRENCIES = ("KES", "USD")
BUNDLE_CHECKOUT_MODES = ("account", "purchase_first")


class CourseBundle(db.Model):
    __tablename__ = "course_bundles"
    __table_args__ = (
        db.CheckConstraint("checkout_mode IN ('account', 'purchase_first')", name="ck_course_bundles_checkout_mode"),
        db.CheckConstraint("available_until IS NULL OR available_from IS NULL OR available_until > available_from",
                           name="ck_course_bundles_window"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # One bundle configuration per Product. RESTRICT: a product whose bundle
    # was ever bought can't be deleted (the products API archives instead).
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, unique=True)
    access_terms = db.Column(db.Text, nullable=True)
    disclosures = db.Column(db.Text, nullable=True)
    checkout_mode = db.Column(db.String(20), nullable=False, default="account", server_default="account")
    available_from = db.Column(db.DateTime(timezone=True), nullable=True)
    available_until = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    product = db.relationship("Product", foreign_keys=[product_id])
    programs = db.relationship("CourseBundleProgram", order_by="CourseBundleProgram.position",
                               cascade="all, delete-orphan", passive_deletes=True)
    prices = db.relationship("CourseBundlePrice", order_by="CourseBundlePrice.currency",
                             cascade="all, delete-orphan", passive_deletes=True)

    # The names the shared purchase code reads from any purchased item.
    @property
    def name(self):
        return self.product.name if self.product else None

    title = name

    @property
    def slug(self):
        return self.product.slug if self.product else None

    # Shared purchase code reads these from any purchased item.
    type = "Course bundle"
    file_format = None

    @property
    def cover_media(self):
        return self.product.cover_media if self.product else None


class CourseBundleProgram(db.Model):
    __tablename__ = "course_bundle_programs"
    __table_args__ = (
        db.UniqueConstraint("bundle_id", "learning_program_id", name="uq_course_bundle_programs_program"),
        db.CheckConstraint("position >= 0", name="ck_course_bundle_programs_position"),
    )

    id = db.Column(db.Integer, primary_key=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("course_bundles.id", ondelete="CASCADE"), nullable=False,
                          index=True)
    # CASCADE: deleting a programme only changes what NEW buyers get; what
    # earlier buyers were sold is in bundle_grants (RESTRICT there).
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="CASCADE"),
                                    nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False, default=0)

    learning_program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])


class CourseBundlePrice(db.Model):
    __tablename__ = "course_bundle_prices"
    __table_args__ = (
        db.UniqueConstraint("bundle_id", "currency", name="uq_course_bundle_prices_currency"),
        db.CheckConstraint("currency IN ('KES', 'USD')", name="ck_course_bundle_prices_currency"),
        # A bundle is never a zero-value Paystack transaction.
        db.CheckConstraint("amount_minor > 0", name="ck_course_bundle_prices_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("course_bundles.id", ondelete="CASCADE"), nullable=False,
                          index=True)
    currency = db.Column(db.String(3), nullable=False)
    amount_minor = db.Column(db.BigInteger, nullable=False)


class BundleGrant(db.Model):
    """One programme one bundle purchase was sold. Immutable."""

    __tablename__ = "bundle_grants"
    __table_args__ = (
        db.UniqueConstraint("purchase_id", "learning_program_id", name="uq_bundle_grants_program"),
    )

    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("resource_purchases.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    # RESTRICT, like ResourcePurchase.learning_program_id: a programme that
    # was ever sold can't be hard-deleted.
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)  # as sold
    position = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    purchase = db.relationship("ResourcePurchase", foreign_keys=[purchase_id])
    learning_program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])


class PurchasePartialRefund(db.Model):
    """A partial refund confirmed outside WSF (e.g. in the Paystack
    dashboard) and recorded here. Append-only; never changes access."""

    __tablename__ = "purchase_partial_refunds"
    __table_args__ = (
        db.CheckConstraint("amount_minor > 0", name="ck_purchase_partial_refunds_positive"),
        db.CheckConstraint("currency IN ('KES', 'USD')", name="ck_purchase_partial_refunds_currency"),
        db.UniqueConstraint("idempotency_key", name="uq_purchase_partial_refunds_key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("resource_purchases.id"), nullable=False, index=True)
    amount_minor = db.Column(db.BigInteger, nullable=False)
    currency = db.Column(db.String(3), nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    provider_reference = db.Column(db.String(100), nullable=True)
    idempotency_key = db.Column(db.String(100), nullable=False)
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    purchase = db.relationship("ResourcePurchase", foreign_keys=[purchase_id])


# Database protections (tests: after_create; real databases: the migration).
GRANT_TRIGGER_SQL = ("CREATE TRIGGER trg_bundle_grants_append_only BEFORE UPDATE ON bundle_grants "
                     "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")
PARTIAL_REFUND_TRIGGER_SQL = ("CREATE TRIGGER trg_purchase_partial_refunds_append_only BEFORE UPDATE OR DELETE ON "
                              "purchase_partial_refunds FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")


def _attach():
    from app.models.finance import APPEND_ONLY_FUNCTION_SQL

    for table, trigger in ((BundleGrant.__table__, GRANT_TRIGGER_SQL),
                           (PurchasePartialRefund.__table__, PARTIAL_REFUND_TRIGGER_SQL)):
        db.event.listen(table, "after_create", db.DDL(APPEND_ONLY_FUNCTION_SQL).execute_if(dialect="postgresql"))
        db.event.listen(table, "after_create", db.DDL(trigger).execute_if(dialect="postgresql"))


_attach()
