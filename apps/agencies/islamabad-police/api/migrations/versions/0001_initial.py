"""Create agency-local complaint intake and event tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_ip_complaints"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "ip_complaints",
        sa.Column("complaint_id", sa.String(length=36), primary_key=True),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.Column("citizen_subject", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("area_label", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("assigned_unit", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("reference", name="uq_ip_complaints_reference"),
    )
    op.create_index("ix_ip_complaints_reference", "ip_complaints", ["reference"])
    op.create_index("ix_ip_complaints_citizen_subject", "ip_complaints", ["citizen_subject"])
    op.create_index("ix_ip_complaints_status", "ip_complaints", ["status"])
    op.create_index("ix_ip_complaints_assigned_unit", "ip_complaints", ["assigned_unit"])
    op.create_index("ix_ip_complaints_subject_created", "ip_complaints", ["citizen_subject", "created_at"])
    op.create_table(
        "ip_complaint_events",
        sa.Column("event_id", sa.String(length=36), primary_key=True),
        sa.Column("complaint_id", sa.String(length=36), nullable=False),
        sa.Column("actor_subject", sa.String(length=200), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ip_complaint_events_complaint_id", "ip_complaint_events", ["complaint_id"])

def downgrade():
    op.drop_index("ix_ip_complaint_events_complaint_id", table_name="ip_complaint_events")
    op.drop_table("ip_complaint_events")
    op.drop_index("ix_ip_complaints_subject_created", table_name="ip_complaints")
    op.drop_index("ix_ip_complaints_assigned_unit", table_name="ip_complaints")
    op.drop_index("ix_ip_complaints_status", table_name="ip_complaints")
    op.drop_index("ix_ip_complaints_citizen_subject", table_name="ip_complaints")
    op.drop_index("ix_ip_complaints_reference", table_name="ip_complaints")
    op.drop_table("ip_complaints")
