"""Add reviewed ownership and share-capital change history."""
from alembic import op
import sqlalchemy as sa

revision = "br_0003_ownership"
down_revision = "br_0002_filings"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "business_registry_ownership_changes",
        sa.Column("change_id", sa.String(36), primary_key=True),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("business_registry_businesses.business_id"), nullable=False),
        sa.Column("proposed_owners", sa.JSON(), nullable=False),
        sa.Column("authorized_share_capital", sa.Integer(), nullable=True),
        sa.Column("paid_up_share_capital", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="PKR"),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="SUBMITTED"),
        sa.Column("submitted_by", sa.String(120), nullable=False),
        sa.Column("registrar_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_business_registry_ownership_changes_business_id", "business_registry_ownership_changes", ["business_id"])
    op.create_index("ix_business_registry_ownership_changes_status", "business_registry_ownership_changes", ["status"])
    op.create_index("ix_business_registry_ownership_changes_business_status", "business_registry_ownership_changes", ["business_id", "status"])

def downgrade():
    op.drop_table("business_registry_ownership_changes")
