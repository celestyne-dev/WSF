"""Purchase confirmation email retries: attempt count and last attempt time.
Existing purchases: 0 attempts, no time (nothing is re-sent for them: the
retry job only picks up "sending"/"failed" rows).

Revision ID: e4b0c8d2f6a3
Revises: d2e8b4c6f0a1
"""
from alembic import op
import sqlalchemy as sa

revision = "e4b0c8d2f6a3"
down_revision = "d2e8b4c6f0a1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("resource_purchases", sa.Column("confirmation_email_attempts", sa.Integer(), nullable=False,
                                                  server_default="0"))
    op.add_column("resource_purchases", sa.Column("confirmation_email_last_attempt_at", sa.DateTime(timezone=True),
                                                  nullable=True))
    op.execute("UPDATE resource_purchases SET confirmation_email_status = 'sending' "
               "WHERE confirmation_email_status = 'pending'")


def downgrade():
    op.drop_column("resource_purchases", "confirmation_email_last_attempt_at")
    op.drop_column("resource_purchases", "confirmation_email_attempts")
