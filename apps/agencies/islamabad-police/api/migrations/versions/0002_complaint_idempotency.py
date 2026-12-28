"""Add citizen-scoped idempotency records for complaint submission retries."""
from alembic import op
import sqlalchemy as sa

revision = "0002_ip_idempotency"
down_revision = "0001_ip_complaints"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "ip_complaint_idempotency",
        sa.Column("idempotency_id", sa.String(length=36), primary_key=True),
        sa.Column("citizen_subject", sa.String(length=200), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("complaint_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("citizen_subject", "key_hash", name="uq_ip_idempotency_subject_key"),
    )
    op.create_index("ix_ip_complaint_idempotency_citizen_subject", "ip_complaint_idempotency", ["citizen_subject"])

def downgrade():
    op.drop_index("ix_ip_complaint_idempotency_citizen_subject", table_name="ip_complaint_idempotency")
    op.drop_table("ip_complaint_idempotency")
