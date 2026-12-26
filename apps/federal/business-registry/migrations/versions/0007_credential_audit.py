"""Add append-only credential administration audit events."""
from alembic import op
import sqlalchemy as sa

revision = "br_0007_credential_audit"
down_revision = "br_0006_registrar_credentials"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "business_registry_credential_audit_events",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("credential_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("operator_id", sa.String(120), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("related_credential_id", sa.String(36), nullable=True),
    )
    op.create_index("ix_business_registry_credential_audit_credential_id",
        "business_registry_credential_audit_events", ["credential_id"])
    op.create_index("ix_business_registry_credential_audit_credential_time",
        "business_registry_credential_audit_events", ["credential_id", "occurred_at"])
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("""CREATE TRIGGER credential_audit_no_update
            BEFORE UPDATE ON business_registry_credential_audit_events
            BEGIN SELECT RAISE(ABORT, 'credential audit events are immutable'); END""")
        op.execute("""CREATE TRIGGER credential_audit_no_delete
            BEFORE DELETE ON business_registry_credential_audit_events
            BEGIN SELECT RAISE(ABORT, 'credential audit events are immutable'); END""")
    elif dialect == "postgresql":
        op.execute("""CREATE FUNCTION reject_credential_audit_mutation() RETURNS trigger AS $$
            BEGIN RAISE EXCEPTION 'credential audit events are immutable'; END;
            $$ LANGUAGE plpgsql""")
        op.execute("""CREATE TRIGGER credential_audit_immutable
            BEFORE UPDATE OR DELETE ON business_registry_credential_audit_events
            FOR EACH ROW EXECUTE FUNCTION reject_credential_audit_mutation()""")

def downgrade():
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS credential_audit_no_update")
        op.execute("DROP TRIGGER IF EXISTS credential_audit_no_delete")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS credential_audit_immutable ON business_registry_credential_audit_events")
        op.execute("DROP FUNCTION IF EXISTS reject_credential_audit_mutation()")
    op.drop_table("business_registry_credential_audit_events")
