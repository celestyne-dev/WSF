"""Shop products: CMS-managed purchase destination. Existing products keep
their behaviour: 'external' when they have a purchase URL, else 'none'.
Nothing becomes an internal (Paystack) checkout until an editor chooses it.

Revision ID: a6d2e0f4b8c5
Revises: f5c1d9e3a7b4
"""
from alembic import op
import sqlalchemy as sa

revision = "a6d2e0f4b8c5"
down_revision = "f5c1d9e3a7b4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("products", sa.Column("purchase_destination", sa.String(20), nullable=False, server_default="none"))
    op.execute("UPDATE products SET purchase_destination = 'external' "
               "WHERE purchase_url IS NOT NULL AND purchase_url <> ''")
    op.create_check_constraint("ck_products_purchase_destination", "products",
                               "purchase_destination IN ('external', 'resource', 'course', 'none')")


def downgrade():
    op.drop_constraint("ck_products_purchase_destination", "products", type_="check")
    op.drop_column("products", "purchase_destination")
