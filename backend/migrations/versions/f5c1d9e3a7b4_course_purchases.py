"""Standalone course purchases: payments and purchases may target a
LearningProgram instead of a Resource (exactly one target), one active
course purchase per account, and LearningProgram.checkout_mode
('account' for every existing programme).

Revision ID: f5c1d9e3a7b4
Revises: e4b0c8d2f6a3
"""
from alembic import op
import sqlalchemy as sa

revision = "f5c1d9e3a7b4"
down_revision = "e4b0c8d2f6a3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_programs", sa.Column("checkout_mode", sa.String(20), nullable=False,
                                                 server_default="account"))
    op.create_check_constraint("ck_learning_programs_checkout_mode", "learning_programs",
                               "checkout_mode IN ('account', 'purchase_first')")
    for table in ("resource_payments", "resource_purchases"):
        op.alter_column(table, "resource_id", existing_type=sa.Integer(), nullable=True)
        op.add_column(table, sa.Column("learning_program_id", sa.Integer(),
                                       sa.ForeignKey("learning_programs.id"), nullable=True))
        op.create_index(f"ix_{table}_learning_program_id", table, ["learning_program_id"])
        op.create_check_constraint(f"ck_{table}_one_target", table,
                                   "num_nonnulls(resource_id, learning_program_id) = 1")
    op.create_index("uq_resource_purchases_user_program_active", "resource_purchases",
                    ["user_id", "learning_program_id"], unique=True,
                    postgresql_where=sa.text("status = 'active' AND user_id IS NOT NULL "
                                             "AND learning_program_id IS NOT NULL"))


def downgrade():
    conn = op.get_bind()
    count = conn.execute(sa.text("SELECT (SELECT count(*) FROM resource_purchases WHERE learning_program_id IS NOT NULL)"
                                 " + (SELECT count(*) FROM resource_payments WHERE learning_program_id IS NOT NULL)")).scalar()
    if count:
        raise RuntimeError(f"{count} course purchase/payment row(s) exist; downgrade would lose them.")
    op.drop_index("uq_resource_purchases_user_program_active", table_name="resource_purchases")
    for table in ("resource_payments", "resource_purchases"):
        op.drop_constraint(f"ck_{table}_one_target", table, type_="check")
        op.drop_index(f"ix_{table}_learning_program_id", table_name=table)
        op.drop_column(table, "learning_program_id")
        op.alter_column(table, "resource_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("ck_learning_programs_checkout_mode", "learning_programs", type_="check")
    op.drop_column("learning_programs", "checkout_mode")
