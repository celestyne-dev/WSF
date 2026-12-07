"""Batch D4: course bundles through the existing purchase pipeline.

- products.purchase_destination may be 'bundle' (check constraint widened).
- course_bundles, course_bundle_programs, course_bundle_prices: a Shop
  product's bundle configuration (current contents and per-currency prices).
- resource_payments.course_bundle_id + bundle_snapshot, and
  resource_purchases.course_bundle_id: a third purchase target. The
  one-target checks become num_nonnulls(resource_id, learning_program_id,
  course_bundle_id) = 1, which every existing row satisfies unchanged.
- bundle_grants: what each bundle purchase was sold (UPDATE refused by
  wsf_append_only()).
- purchase_partial_refunds: append-only partial refund records.

Purely additive. No existing row is modified and no existing behaviour
changes: no product has the 'bundle' destination until staff set one.

Downgrade drops the bundle tables and columns. Any bundle purchases and
their grants would be LOST, and the one-target checks would then fail for
those rows, so downgrade refuses while any bundle payment exists.

Revision ID: d4b0c2e4f6a8
Revises: d3a0e2f4b6c8
"""
from alembic import op
import sqlalchemy as sa

revision = "d4b0c2e4f6a8"
down_revision = "d3a0e2f4b6c8"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_products_purchase_destination", "products", type_="check")
    op.create_check_constraint("ck_products_purchase_destination", "products",
                               "purchase_destination IN ('external', 'resource', 'course', 'bundle', 'none')")

    op.create_table(
        "course_bundles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False, unique=True),
        sa.Column("access_terms", sa.Text(), nullable=True),
        sa.Column("disclosures", sa.Text(), nullable=True),
        sa.Column("checkout_mode", sa.String(20), nullable=False, server_default="account"),
        sa.Column("available_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("checkout_mode IN ('account', 'purchase_first')", name="ck_course_bundles_checkout_mode"),
        sa.CheckConstraint("available_until IS NULL OR available_from IS NULL OR available_until > available_from",
                           name="ck_course_bundles_window"),
    )
    op.create_table(
        "course_bundle_programs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bundle_id", sa.Integer(), sa.ForeignKey("course_bundles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("bundle_id", "learning_program_id", name="uq_course_bundle_programs_program"),
        sa.CheckConstraint("position >= 0", name="ck_course_bundle_programs_position"),
    )
    op.create_index("ix_course_bundle_programs_bundle_id", "course_bundle_programs", ["bundle_id"])
    op.create_index("ix_course_bundle_programs_learning_program_id", "course_bundle_programs", ["learning_program_id"])
    op.create_table(
        "course_bundle_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bundle_id", sa.Integer(), sa.ForeignKey("course_bundles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("bundle_id", "currency", name="uq_course_bundle_prices_currency"),
        sa.CheckConstraint("currency IN ('KES', 'USD')", name="ck_course_bundle_prices_currency"),
        sa.CheckConstraint("amount_minor > 0", name="ck_course_bundle_prices_positive"),
    )
    op.create_index("ix_course_bundle_prices_bundle_id", "course_bundle_prices", ["bundle_id"])

    op.add_column("resource_payments", sa.Column("course_bundle_id", sa.Integer(),
                                                 sa.ForeignKey("course_bundles.id"), nullable=True))
    op.add_column("resource_payments", sa.Column("bundle_snapshot", sa.JSON(), nullable=True))
    op.create_index("ix_resource_payments_course_bundle_id", "resource_payments", ["course_bundle_id"])
    op.drop_constraint("ck_resource_payments_one_target", "resource_payments", type_="check")
    op.create_check_constraint("ck_resource_payments_one_target", "resource_payments",
                               "num_nonnulls(resource_id, learning_program_id, course_bundle_id) = 1")

    op.add_column("resource_purchases", sa.Column("course_bundle_id", sa.Integer(),
                                                  sa.ForeignKey("course_bundles.id"), nullable=True))
    op.create_index("ix_resource_purchases_course_bundle_id", "resource_purchases", ["course_bundle_id"])
    op.drop_constraint("ck_resource_purchases_one_target", "resource_purchases", type_="check")
    op.create_check_constraint("ck_resource_purchases_one_target", "resource_purchases",
                               "num_nonnulls(resource_id, learning_program_id, course_bundle_id) = 1")
    op.create_index("uq_resource_purchases_user_bundle_active", "resource_purchases", ["user_id", "course_bundle_id"],
                    unique=True,
                    postgresql_where=sa.text("status = 'active' AND user_id IS NOT NULL AND course_bundle_id IS NOT NULL"))

    op.create_table(
        "bundle_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("resource_purchases.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("purchase_id", "learning_program_id", name="uq_bundle_grants_program"),
    )
    op.create_index("ix_bundle_grants_purchase_id", "bundle_grants", ["purchase_id"])
    op.create_index("ix_bundle_grants_learning_program_id", "bundle_grants", ["learning_program_id"])
    op.create_table(
        "purchase_partial_refunds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("resource_purchases.id"), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("provider_reference", sa.String(100), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_purchase_partial_refunds_positive"),
        sa.CheckConstraint("currency IN ('KES', 'USD')", name="ck_purchase_partial_refunds_currency"),
        sa.UniqueConstraint("idempotency_key", name="uq_purchase_partial_refunds_key"),
    )
    op.create_index("ix_purchase_partial_refunds_purchase_id", "purchase_partial_refunds", ["purchase_id"])
    # wsf_append_only() exists since D1b (body last replaced in D3a).
    op.execute("CREATE TRIGGER trg_bundle_grants_append_only BEFORE UPDATE ON bundle_grants "
               "FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")
    op.execute("CREATE TRIGGER trg_purchase_partial_refunds_append_only BEFORE UPDATE OR DELETE ON "
               "purchase_partial_refunds FOR EACH ROW EXECUTE FUNCTION wsf_append_only();")


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM resource_payments WHERE course_bundle_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Refusing to downgrade: bundle payments exist and would be lost.")
    if bind.execute(sa.text("SELECT 1 FROM products WHERE purchase_destination = 'bundle' LIMIT 1")).first():
        raise RuntimeError("Refusing to downgrade: products use the 'bundle' destination. Change them first.")
    op.execute("DROP TRIGGER IF EXISTS trg_purchase_partial_refunds_append_only ON purchase_partial_refunds")
    op.execute("DROP TRIGGER IF EXISTS trg_bundle_grants_append_only ON bundle_grants")
    op.drop_table("purchase_partial_refunds")
    op.drop_table("bundle_grants")
    op.drop_index("uq_resource_purchases_user_bundle_active", table_name="resource_purchases")
    op.drop_constraint("ck_resource_purchases_one_target", "resource_purchases", type_="check")
    op.create_check_constraint("ck_resource_purchases_one_target", "resource_purchases",
                               "num_nonnulls(resource_id, learning_program_id) = 1")
    op.drop_index("ix_resource_purchases_course_bundle_id", table_name="resource_purchases")
    op.drop_column("resource_purchases", "course_bundle_id")
    op.drop_constraint("ck_resource_payments_one_target", "resource_payments", type_="check")
    op.create_check_constraint("ck_resource_payments_one_target", "resource_payments",
                               "num_nonnulls(resource_id, learning_program_id) = 1")
    op.drop_index("ix_resource_payments_course_bundle_id", table_name="resource_payments")
    op.drop_column("resource_payments", "bundle_snapshot")
    op.drop_column("resource_payments", "course_bundle_id")
    op.drop_table("course_bundle_prices")
    op.drop_table("course_bundle_programs")
    op.drop_table("course_bundles")
    op.drop_constraint("ck_products_purchase_destination", "products", type_="check")
    op.create_check_constraint("ck_products_purchase_destination", "products",
                               "purchase_destination IN ('external', 'resource', 'course', 'none')")
