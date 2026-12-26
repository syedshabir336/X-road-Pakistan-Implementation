"""Create Balochistan synthetic civil registry tables.

Revision ID: 0001_civil_registry
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_civil_registry"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "balochistan_local_government_offices",
        sa.Column("office_code", sa.String(length=40), primary_key=True),
        sa.Column("office_name", sa.String(length=160), nullable=False),
        sa.Column("office_type", sa.String(length=32), nullable=False),
        sa.Column("district_code", sa.String(length=24), nullable=False),
        sa.Column("district_name", sa.String(length=100), nullable=False),
        sa.Column("tehsil_or_town", sa.String(length=100), nullable=False),
        sa.Column("parent_office_code", sa.String(length=40), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("data_classification", sa.String(length=20), server_default="SYNTHETIC", nullable=False),
    )
    op.create_index("ix_balochistan_local_government_offices_office_name", "balochistan_local_government_offices", ["office_name"])
    op.create_index("ix_balochistan_local_government_offices_office_type", "balochistan_local_government_offices", ["office_type"])
    op.create_index("ix_balochistan_local_government_offices_district_code", "balochistan_local_government_offices", ["district_code"])

    op.create_table(
        "balochistan_civil_registrations",
        sa.Column("registration_id", sa.String(length=36), primary_key=True),
        sa.Column("registration_number", sa.String(length=48), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column("local_government_code", sa.String(length=40), sa.ForeignKey("balochistan_local_government_offices.office_code"), nullable=False),
        sa.Column("local_government_name", sa.String(length=160), nullable=False),
        sa.Column("district_code", sa.String(length=24), nullable=False),
        sa.Column("district_name", sa.String(length=100), nullable=False),
        sa.Column("tehsil_or_town", sa.String(length=100), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("event_place", sa.String(length=200), nullable=False),
        sa.Column("subject_name", sa.String(length=160), nullable=False),
        sa.Column("father_or_groom_name", sa.String(length=160), nullable=True),
        sa.Column("mother_or_bride_name", sa.String(length=160), nullable=True),
        sa.Column("other_party_name", sa.String(length=160), nullable=True),
        sa.Column("applicant_name", sa.String(length=160), nullable=False),
        sa.Column("applicant_relationship", sa.String(length=80), nullable=False),
        sa.Column("supporting_reference", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SUBMITTED"),
        sa.Column("certificate_number", sa.String(length=48), nullable=True, unique=True),
        sa.Column("data_classification", sa.String(length=20), nullable=False, server_default="SYNTHETIC"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("registration_number", "event_type", "local_government_code", "district_code", "status"):
        op.create_index(f"ix_balochistan_civil_registrations_{column}", "balochistan_civil_registrations", [column])

    op.create_table(
        "balochistan_civil_registration_audit",
        sa.Column("audit_id", sa.String(length=36), primary_key=True),
        sa.Column("registration_id", sa.String(length=36), sa.ForeignKey("balochistan_civil_registrations.registration_id"), nullable=False),
        sa.Column("previous_status", sa.String(length=24), nullable=True),
        sa.Column("new_status", sa.String(length=24), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_balochistan_civil_registration_audit_registration_id", "balochistan_civil_registration_audit", ["registration_id"])


def downgrade():
    op.drop_index("ix_balochistan_civil_registration_audit_registration_id", table_name="balochistan_civil_registration_audit")
    op.drop_table("balochistan_civil_registration_audit")
    for column in ("registration_number", "event_type", "local_government_code", "district_code", "status"):
        op.drop_index(f"ix_balochistan_civil_registrations_{column}", table_name="balochistan_civil_registrations")
    op.drop_table("balochistan_civil_registrations")
    for column in ("office_name", "office_type", "district_code"):
        op.drop_index(f"ix_balochistan_local_government_offices_{column}", table_name="balochistan_local_government_offices")
    op.drop_table("balochistan_local_government_offices")
