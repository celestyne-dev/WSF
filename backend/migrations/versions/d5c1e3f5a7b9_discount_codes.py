"""Batch D5: discount codes on the existing ResourcePayment checkout.

- discount_codes, discount_code_targets, discount_code_accounts: staff
  configuration (disabled by default; the commerce activation flag
  "discountCodes" is also off by default).
- discount_redemptions: one row per discounted payment (reserved,
  redeemed, released, refunded). RESTRICT to its code and payment.
- resource_payments.discount_snapshot: the code and amounts as applied
  when checkout started (NULL for every existing payment).

Purely additive: no existing row or price is modified.

Downgrade drops these tables and the column. A discounted payment would
lose the record of its discount, so downgrade refuses while any
redemption exists.

Revision ID: d5c1e3f5a7b9
Revises: d4b0c2e4f6a8
"""
from alembic import op
import sqlalchemy as sa

revision = "d5c1e3f5a7b9"
down_revision = "d4b0c2e4f6a8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "discount_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="disabled"),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("percent_bps", sa.Integer(), nullable=True),
        sa.Column("fixed_amounts", sa.JSON(), nullable=True),
        sa.Column("currencies", sa.JSON(), nullable=True),
        sa.Column("scope", sa.String(20), nullable=False, server_default="selected"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_redemptions", sa.Integer(), nullable=True),
        sa.Column("max_per_customer", sa.Integer(), nullable=True),
        sa.Column("min_purchase", sa.JSON(), nullable=True),
        sa.Column("first_purchase_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("restricted_to_accounts", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("refund_restores_use", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('percentage', 'fixed')", name="ck_discount_codes_kind"),
        sa.CheckConstraint("status IN ('enabled', 'disabled')", name="ck_discount_codes_status"),
        sa.CheckConstraint("scope IN ('all', 'selected')", name="ck_discount_codes_scope"),
        sa.CheckConstraint("kind <> 'percentage' OR (percent_bps BETWEEN 1 AND 9999)",
                           name="ck_discount_codes_percent_range"),
        sa.CheckConstraint("kind <> 'fixed' OR fixed_amounts IS NOT NULL", name="ck_discount_codes_fixed_amounts"),
        sa.CheckConstraint("max_redemptions IS NULL OR max_redemptions > 0", name="ck_discount_codes_max"),
        sa.CheckConstraint("max_per_customer IS NULL OR max_per_customer > 0", name="ck_discount_codes_per_customer"),
        sa.CheckConstraint("ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
                           name="ck_discount_codes_window"),
    )
    op.create_table(
        "discount_code_targets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("discount_code_id", sa.Integer(), sa.ForeignKey("discount_codes.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.UniqueConstraint("discount_code_id", "target_type", "target_id", name="uq_discount_code_targets"),
        sa.CheckConstraint("target_type IN ('resource', 'course', 'bundle')", name="ck_discount_code_targets_type"),
    )
    op.create_index("ix_discount_code_targets_discount_code_id", "discount_code_targets", ["discount_code_id"])
    op.create_table(
        "discount_code_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("discount_code_id", sa.Integer(), sa.ForeignKey("discount_codes.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("discount_code_id", "user_id", name="uq_discount_code_accounts"),
    )
    op.create_index("ix_discount_code_accounts_discount_code_id", "discount_code_accounts", ["discount_code_id"])
    op.create_index("ix_discount_code_accounts_user_id", "discount_code_accounts", ["user_id"])
    op.add_column("resource_payments", sa.Column("discount_snapshot", sa.JSON(), nullable=True))
    op.create_table(
        "discount_redemptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("discount_code_id", sa.Integer(), sa.ForeignKey("discount_codes.id"), nullable=False),
        sa.Column("resource_payment_id", sa.Integer(), sa.ForeignKey("resource_payments.id"), nullable=False,
                  unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="reserved"),
        sa.Column("release_reason", sa.String(40), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("list_minor", sa.BigInteger(), nullable=False),
        sa.Column("discount_minor", sa.BigInteger(), nullable=False),
        sa.Column("charged_minor", sa.BigInteger(), nullable=False),
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redeemed_late", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('reserved', 'redeemed', 'released', 'refunded')",
                           name="ck_discount_redemptions_status"),
        sa.CheckConstraint("discount_minor > 0 AND charged_minor > 0 AND list_minor = discount_minor + charged_minor",
                           name="ck_discount_redemptions_amounts"),
        sa.CheckConstraint("currency IN ('KES', 'USD')", name="ck_discount_redemptions_currency"),
    )
    op.create_index("ix_discount_redemptions_discount_code_id", "discount_redemptions", ["discount_code_id"])
    op.create_index("ix_discount_redemptions_user_id", "discount_redemptions", ["user_id"])
    op.create_index("ix_discount_redemptions_status", "discount_redemptions", ["status"])


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM discount_redemptions LIMIT 1")).first():
        raise RuntimeError("Refusing to downgrade: discount redemptions exist and their records would be lost.")
    op.drop_table("discount_redemptions")
    op.drop_column("resource_payments", "discount_snapshot")
    op.drop_table("discount_code_accounts")
    op.drop_table("discount_code_targets")
    op.drop_table("discount_codes")
