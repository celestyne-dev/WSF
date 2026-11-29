"""Guest checkout (Phase 1): checkout modes, guest purchase/payment fields,
refund/revocation states, purchase-bound download tokens and email access
tokens.

Existing data keeps its behaviour:
- every existing Resource, payment and purchase gets checkout_mode
  'account' (sign-in required, exactly as before); nothing becomes guest-
  purchasable until an editor changes it;
- guest-only fields (customer email/name, terms, claim, email status) stay
  NULL ("not recorded") on existing rows; nothing is inferred from the
  account;
- existing purchases get an order number derived from their id (an
  identifier, not a fact about the customer);
- the one-purchase-per-account rule becomes "one ACTIVE purchase per
  account", which every existing row (all 'active') already satisfies.

Revision ID: d2e8b4c6f0a1
Revises: c1f7a9d3e5b8
"""
from alembic import op
import sqlalchemy as sa

revision = "d2e8b4c6f0a1"
down_revision = "c1f7a9d3e5b8"
branch_labels = None
depends_on = None

MODE_CHECK = "checkout_mode IN ('account', 'guest')"


def upgrade():
    op.add_column("resources", sa.Column("checkout_mode", sa.String(20), nullable=False, server_default="account"))
    op.create_check_constraint("ck_resources_checkout_mode", "resources", MODE_CHECK)

    for name, col in (
        ("checkout_mode", sa.Column("checkout_mode", sa.String(20), nullable=False, server_default="account")),
        ("customer_name", sa.Column("customer_name", sa.String(200), nullable=True)),
        ("terms_version", sa.Column("terms_version", sa.String(120), nullable=True)),
        ("terms_accepted_at", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True)),
        ("checkout_session_hash", sa.Column("checkout_session_hash", sa.String(64), nullable=True)),
    ):
        op.add_column("resource_payments", col)
    op.create_check_constraint("ck_resource_payments_checkout_mode", "resource_payments", MODE_CHECK)

    for col in (
        sa.Column("order_number", sa.String(30), nullable=True),
        sa.Column("checkout_mode", sa.String(20), nullable=False, server_default="account"),
        sa.Column("customer_email", sa.String(255), nullable=True),
        sa.Column("customer_name", sa.String(200), nullable=True),
        sa.Column("terms_version", sa.String(120), nullable=True),
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(300), nullable=True),
        sa.Column("confirmation_email_status", sa.String(20), nullable=True),
        sa.Column("confirmation_email_sent_at", sa.DateTime(timezone=True), nullable=True),
    ):
        op.add_column("resource_purchases", col)
    op.execute("UPDATE resource_purchases SET order_number = 'WSFP-' || lpad(id::text, 6, '0') "
               "WHERE order_number IS NULL")
    op.create_unique_constraint("uq_resource_purchases_order_number", "resource_purchases", ["order_number"])
    op.create_check_constraint("ck_resource_purchases_checkout_mode", "resource_purchases", MODE_CHECK)
    op.drop_constraint("ck_resource_purchases_status", "resource_purchases", type_="check")
    op.create_check_constraint("ck_resource_purchases_status", "resource_purchases",
                               "status IN ('active', 'refunded', 'revoked')")
    op.drop_index("uq_resource_purchases_user_resource", table_name="resource_purchases")
    op.create_index("uq_resource_purchases_user_resource_active", "resource_purchases", ["user_id", "resource_id"],
                    unique=True, postgresql_where=sa.text("status = 'active' AND user_id IS NOT NULL"))
    op.create_index("ix_resource_purchases_customer_email", "resource_purchases", [sa.text("lower(customer_email)")])

    op.add_column("resource_download_tokens", sa.Column(
        "purchase_id", sa.Integer(), sa.ForeignKey("resource_purchases.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_resource_download_tokens_purchase_id", "resource_download_tokens", ["purchase_id"])

    op.create_table(
        "purchase_access_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("resource_purchases.id", ondelete="CASCADE"),
                  nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("purpose IN ('access', 'recovery')", name="ck_purchase_access_tokens_purpose"),
        sa.CheckConstraint("(purpose = 'access' AND purchase_id IS NOT NULL) OR "
                           "(purpose = 'recovery' AND email IS NOT NULL)", name="ck_purchase_access_tokens_binding"),
    )
    op.create_index("ix_purchase_access_tokens_token_hash", "purchase_access_tokens", ["token_hash"], unique=True)
    op.create_index("ix_purchase_access_tokens_purchase_id", "purchase_access_tokens", ["purchase_id"])
    op.create_index("ix_purchase_access_tokens_email", "purchase_access_tokens", ["email"])


def downgrade():
    # Refuses rather than silently dropping guest purchases or refund states
    # that the previous schema cannot represent.
    conn = op.get_bind()
    blocking = conn.execute(sa.text(
        "SELECT count(*) FROM resource_purchases WHERE user_id IS NULL AND checkout_mode = 'guest' "
        "OR status <> 'active'")).scalar()
    if blocking:
        raise RuntimeError(f"{blocking} guest/refunded/revoked purchase(s) exist; downgrade would lose them.")
    op.drop_table("purchase_access_tokens")
    op.drop_index("ix_resource_download_tokens_purchase_id", table_name="resource_download_tokens")
    op.drop_column("resource_download_tokens", "purchase_id")
    op.drop_index("ix_resource_purchases_customer_email", table_name="resource_purchases")
    op.drop_index("uq_resource_purchases_user_resource_active", table_name="resource_purchases")
    op.create_index("uq_resource_purchases_user_resource", "resource_purchases", ["user_id", "resource_id"],
                    unique=True)
    op.drop_constraint("ck_resource_purchases_status", "resource_purchases", type_="check")
    op.create_check_constraint("ck_resource_purchases_status", "resource_purchases", "status IN ('active')")
    op.drop_constraint("ck_resource_purchases_checkout_mode", "resource_purchases", type_="check")
    op.drop_constraint("uq_resource_purchases_order_number", "resource_purchases", type_="unique")
    for column in ("confirmation_email_sent_at", "confirmation_email_status", "revocation_reason", "revoked_at",
                   "claimed_at", "terms_accepted_at", "terms_version", "customer_name", "customer_email",
                   "checkout_mode", "order_number"):
        op.drop_column("resource_purchases", column)
    op.drop_constraint("ck_resource_payments_checkout_mode", "resource_payments", type_="check")
    for column in ("checkout_session_hash", "terms_accepted_at", "terms_version", "customer_name", "checkout_mode"):
        op.drop_column("resource_payments", column)
    op.drop_constraint("ck_resources_checkout_mode", "resources", type_="check")
    op.drop_column("resources", "checkout_mode")
