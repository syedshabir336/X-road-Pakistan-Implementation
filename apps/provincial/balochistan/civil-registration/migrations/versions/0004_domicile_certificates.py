"""Create Local/Domicile certificate application and audit tables."""
from alembic import op
import sqlalchemy as sa

revision = "0004_domicile_certificates"
down_revision = "0003_login_throttle"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("balochistan_domicile_applications",
        sa.Column("application_id", sa.String(36), primary_key=True),
        sa.Column("application_number", sa.String(48), nullable=False, unique=True),
        sa.Column("certificate_type", sa.String(16), nullable=False),
        sa.Column("applicant_subject", sa.String(160), nullable=False),
        sa.Column("applicant_name", sa.String(160), nullable=False),
        sa.Column("cnic_last4", sa.String(4), nullable=False),
        sa.Column("identity_verification_ref", sa.String(160), nullable=False),
        sa.Column("district_code", sa.String(24), nullable=False),
        sa.Column("tehsil_or_town", sa.String(100), nullable=False),
        sa.Column("permanent_address", sa.Text(), nullable=False),
        sa.Column("current_address", sa.Text(), nullable=False),
        sa.Column("document_references", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="SUBMITTED"),
        sa.Column("policy_version", sa.String(40), nullable=False),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("verified_by", sa.String(160), nullable=True),
        sa.Column("approved_by", sa.String(160), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("certificate_number", sa.String(48), nullable=True, unique=True),
        sa.Column("verification_token_hash", sa.String(64), nullable=True, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    for col in ["application_number","certificate_type","applicant_subject","district_code","status"]:
        op.create_index("ix_balochistan_domicile_applications_"+col,"balochistan_domicile_applications",[col])
    op.create_table("balochistan_domicile_application_audit",
        sa.Column("audit_id", sa.String(36), primary_key=True),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("balochistan_domicile_applications.application_id"), nullable=False),
        sa.Column("previous_status", sa.String(32), nullable=True),
        sa.Column("new_status", sa.String(32), nullable=False),
        sa.Column("actor", sa.String(160), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_balochistan_domicile_application_audit_application_id","balochistan_domicile_application_audit",["application_id"])

def downgrade():
    op.drop_index("ix_balochistan_domicile_application_audit_application_id",table_name="balochistan_domicile_application_audit")
    op.drop_table("balochistan_domicile_application_audit")
    for col in ["status","district_code","applicant_subject","certificate_type","application_number"]:
        op.drop_index("ix_balochistan_domicile_applications_"+col,table_name="balochistan_domicile_applications")
    op.drop_table("balochistan_domicile_applications")
