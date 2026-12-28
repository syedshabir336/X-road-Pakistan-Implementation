"""Add synthetic Balochistan partnership registration workflow."""
from alembic import op
import sqlalchemy as sa

revision = "br_0008_balochistan_partnership"
down_revision = "br_0007_credential_audit"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "business_registry_partnership_applications",
        sa.Column("application_id", sa.String(36), primary_key=True),
        sa.Column("jurisdiction", sa.String(32), nullable=False),
        sa.Column("applicant_reference", sa.String(120), nullable=False),
        sa.Column("firm_name", sa.String(200), nullable=False),
        sa.Column("principal_place_of_business", sa.String(500), nullable=False),
        sa.Column("other_places_of_business", sa.JSON(), nullable=False),
        sa.Column("partners", sa.JSON(), nullable=False),
        sa.Column("firm_duration", sa.String(200), nullable=False),
        sa.Column("signature_mode", sa.String(16), nullable=False),
        sa.Column("authorised_agents", sa.JSON(), nullable=False),
        sa.Column("prescribed_verification", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("applicant_declaration", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("registrar_note", sa.Text(), nullable=True),
        sa.Column("official_registration_number", sa.String(100), nullable=True, unique=True),
        sa.Column("decision_actor", sa.String(120), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_business_registry_partnership_applications_applicant_reference",
                    "business_registry_partnership_applications", ["applicant_reference"])
    op.create_index("ix_br_partnership_applicant_status",
                    "business_registry_partnership_applications", ["applicant_reference", "status"])
    op.create_index("ix_br_partnership_jurisdiction_status",
                    "business_registry_partnership_applications", ["jurisdiction", "status"])
    op.create_table(
        "business_registry_partnership_workflow_events",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("application_id", sa.String(36),
                  sa.ForeignKey("business_registry_partnership_applications.application_id"), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("previous_status", sa.String(32), nullable=True),
        sa.Column("new_status", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_business_registry_partnership_workflow_events_application_id",
                    "business_registry_partnership_workflow_events", ["application_id"])
    op.create_index("ix_br_partnership_events_application_time",
                    "business_registry_partnership_workflow_events", ["application_id", "occurred_at"])
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("""CREATE TRIGGER partnership_workflow_events_no_update
            BEFORE UPDATE ON business_registry_partnership_workflow_events
            BEGIN SELECT RAISE(ABORT, 'partnership workflow events are immutable'); END""")
        op.execute("""CREATE TRIGGER partnership_workflow_events_no_delete
            BEFORE DELETE ON business_registry_partnership_workflow_events
            BEGIN SELECT RAISE(ABORT, 'partnership workflow events are immutable'); END""")
    elif dialect == "postgresql":
        op.execute("""CREATE FUNCTION reject_partnership_workflow_event_mutation() RETURNS trigger AS $$
            BEGIN RAISE EXCEPTION 'partnership workflow events are immutable'; END;
            $$ LANGUAGE plpgsql""")
        op.execute("""CREATE TRIGGER partnership_workflow_events_immutable
            BEFORE UPDATE OR DELETE ON business_registry_partnership_workflow_events
            FOR EACH ROW EXECUTE FUNCTION reject_partnership_workflow_event_mutation()""")


def downgrade():
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS partnership_workflow_events_no_update")
        op.execute("DROP TRIGGER IF EXISTS partnership_workflow_events_no_delete")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS partnership_workflow_events_immutable ON business_registry_partnership_workflow_events")
        op.execute("DROP FUNCTION IF EXISTS reject_partnership_workflow_event_mutation()")
    op.drop_table("business_registry_partnership_workflow_events")
    op.drop_table("business_registry_partnership_applications")
