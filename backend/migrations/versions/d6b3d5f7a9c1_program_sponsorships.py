"""Batch D6b: sponsored learning programmes.

- program_sponsorships: links an existing Sponsor campaign to one learning
  programme or one learning path, with the agreement reference, model,
  approved acknowledgement and disclosure text, optional logo, dates, an
  optional linked discount code (subsidised access), and whether the
  aggregate report may be shared with the sponsor.

Purely additive: no existing row, price, access rule or certificate is
modified. The commerce activation flag sponsoredDiscounts stays off.

Downgrade drops the table. It refuses while any sponsorship other than a
draft exists (that would erase the sponsorship history).

Revision ID: d6b3d5f7a9c1
Revises: d6a2c4e6f8b0
"""
from alembic import op
import sqlalchemy as sa

revision = "d6b3d5f7a9c1"
down_revision = "d6a2c4e6f8b0"
branch_labels = None
depends_on = None

CREATE_SQL = """
CREATE TABLE program_sponsorships (
	id SERIAL NOT NULL, 
	sponsor_id INTEGER NOT NULL, 
	learning_program_id INTEGER, 
	learning_path_id INTEGER, 
	reference VARCHAR(120) NOT NULL, 
	status VARCHAR(20) DEFAULT 'draft' NOT NULL, 
	sponsorship_model VARCHAR(40) NOT NULL, 
	acknowledgement_label VARCHAR(40) NOT NULL, 
	acknowledgement_text VARCHAR(500), 
	disclosure_text VARCHAR(1000), 
	logo_media_id INTEGER, 
	starts_on DATE, 
	ends_on DATE, 
	terms_summary TEXT, 
	access_arrangement TEXT, 
	discount_code_id INTEGER, 
	reporting_permitted BOOLEAN DEFAULT false NOT NULL, 
	end_reason VARCHAR(500), 
	created_by_id INTEGER, 
	activated_by_id INTEGER, 
	activated_at TIMESTAMP WITH TIME ZONE, 
	ended_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_program_sponsorships_status CHECK (status IN ('draft', 'active', 'ended', 'withdrawn')), 
	CONSTRAINT ck_program_sponsorships_model CHECK (sponsorship_model IN ('full_access', 'subsidised_access', 'content_development', 'campaign', 'professional_development')), 
	CONSTRAINT ck_program_sponsorships_label CHECK (acknowledgement_label IN ('Sponsored by', 'Supported by', 'Developed in partnership with')), 
	CONSTRAINT ck_program_sponsorships_one_target CHECK ((learning_program_id IS NULL) <> (learning_path_id IS NULL)), 
	CONSTRAINT ck_program_sponsorships_dates CHECK (ends_on IS NULL OR starts_on IS NULL OR ends_on >= starts_on), 
	FOREIGN KEY(sponsor_id) REFERENCES sponsors (id) ON DELETE RESTRICT, 
	FOREIGN KEY(learning_program_id) REFERENCES learning_programs (id) ON DELETE RESTRICT, 
	FOREIGN KEY(learning_path_id) REFERENCES learning_paths (id) ON DELETE RESTRICT, 
	FOREIGN KEY(logo_media_id) REFERENCES media (id) ON DELETE SET NULL, 
	FOREIGN KEY(discount_code_id) REFERENCES discount_codes (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(activated_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_program_sponsorships_learning_program_id ON program_sponsorships (learning_program_id);
CREATE INDEX ix_program_sponsorships_sponsor_id ON program_sponsorships (sponsor_id);
CREATE INDEX ix_program_sponsorships_learning_path_id ON program_sponsorships (learning_path_id);
CREATE INDEX ix_program_sponsorships_discount_code_id ON program_sponsorships (discount_code_id);
"""


def upgrade():
    for statement in [s.strip() for s in CREATE_SQL.split(";") if s.strip()]:
        op.execute(statement)


def downgrade():
    bind = op.get_bind()
    kept = bind.execute(sa.text("SELECT count(*) FROM program_sponsorships WHERE status <> 'draft'")).scalar()
    if kept:
        raise RuntimeError(f"Refusing to downgrade: {kept} activated sponsorship record(s) would be lost.")
    op.execute("DROP TABLE program_sponsorships")
