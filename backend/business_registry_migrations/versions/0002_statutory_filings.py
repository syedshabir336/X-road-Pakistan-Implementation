"""Add statutory filings to the national business registry."""
from alembic import op
import sqlalchemy as sa

revision = "br_0002_filings"
down_revision = "br_0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "business_registry_filings",
        sa.Column("filing_id", sa.String(36), primary_key=True),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("business_registry_businesses.business_id"), nullable=False),
        sa.Column("filing_type", sa.String(48), nullable=False),
        sa.Column("reporting_period", sa.String(20), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="SUBMITTED"),
        sa.Column("submitted_by", sa.String(120), nullable=False),
        sa.Column("registrar_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_business_registry_filings_business_id", "business_registry_filings", ["business_id"])
    op.create_index("ix_business_registry_filings_filing_type", "business_registry_filings", ["filing_type"])
    op.create_index("ix_business_registry_filings_status", "business_registry_filings", ["status"])
    op.create_index("ix_business_registry_filings_business_status", "business_registry_filings", ["business_id", "status"])

def downgrade():
    op.drop_table("business_registry_filings")
