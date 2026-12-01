"""Learning expansion Phase 4: protected learning materials.

- learning_materials: one protected file (PDF/DOCX/XLSX/PPTX) uploaded for a
  Learning program, stored in PROTECTED_MEDIA_ROOT under a server-generated
  name (same storage as premium Resource files; never under /media).
- learning_material_tokens: hashed, 10-minute download tokens bound to
  (material, lesson, user).

Purely additive: no existing table or row changes. Lessons reference a
material from their JSON content ({"type": "material", "materialId": N}).

Downgrade drops both tables. The material ROWS are lost (title, original
filename, which program it belongs to); the files stay on disk in
PROTECTED_MEDIA_ROOT, unreferenced, and lesson `material` blocks then show
"This material is no longer available". Re-upgrading recreates empty tables.

Revision ID: a3c5e7f9b1d2
Revises: f2b4d6a8c0e1
"""
from alembic import op
import sqlalchemy as sa

revision = "a3c5e7f9b1d2"
down_revision = "f2b4d6a8c0e1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("learning_program_id", sa.Integer(), sa.ForeignKey("learning_programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("protected_file_path", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("file_format", sa.String(length=10), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("protected_file_path", name="uq_learning_materials_protected_file_path"),
    )
    op.create_index("ix_learning_materials_learning_program_id", "learning_materials", ["learning_program_id"])
    op.create_table(
        "learning_material_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("learning_materials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("learning_lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learning_material_tokens_material_id", "learning_material_tokens", ["material_id"])
    op.create_index("ix_learning_material_tokens_token_hash", "learning_material_tokens", ["token_hash"], unique=True)


def downgrade():
    op.drop_index("ix_learning_material_tokens_token_hash", table_name="learning_material_tokens")
    op.drop_index("ix_learning_material_tokens_material_id", table_name="learning_material_tokens")
    op.drop_table("learning_material_tokens")
    op.drop_index("ix_learning_materials_learning_program_id", table_name="learning_materials")
    op.drop_table("learning_materials")
