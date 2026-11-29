"""Job location fields for JobPosting structured data (Phase B):
street_address, address_region, postal_code, additional_locations,
applicant_country_codes. Optional; existing jobs keep every value they have.

Backfill: only applicant_country_codes, and only where it is certain — a
fully remote job already scoped to one country (remote_scope = 'country')
gets that country. Nothing else is derived: free-text `location` is not
reliable enough to split into address parts.

Revision ID: a8d4b2f6c0e3
Revises: f7c3a9e5b1d6
"""
from alembic import op
import sqlalchemy as sa

revision = "a8d4b2f6c0e3"
down_revision = "f7c3a9e5b1d6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("street_address", sa.String(200)))
    op.add_column("jobs", sa.Column("address_region", sa.String(120)))
    op.add_column("jobs", sa.Column("postal_code", sa.String(20)))
    op.add_column("jobs", sa.Column("additional_locations", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("jobs", sa.Column("applicant_country_codes", sa.JSON(), nullable=False, server_default="[]"))
    op.execute("UPDATE jobs SET applicant_country_codes = json_build_array(country_code) "
               "WHERE work_mode = 'Remote' AND remote_scope = 'country' AND country_code IS NOT NULL")


def downgrade():
    for column in ("applicant_country_codes", "additional_locations", "postal_code", "address_region", "street_address"):
        op.drop_column("jobs", column)
