"""Initial independent national business registry schema."""
from alembic import op
import sqlalchemy as sa

revision="br_0001_initial"
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("business_registry_businesses",
        sa.Column("business_id",sa.String(36),primary_key=True),
        sa.Column("registration_number",sa.String(48),nullable=True,unique=True),
        sa.Column("name",sa.String(200),nullable=False),
        sa.Column("name_normalized",sa.String(200),nullable=False,unique=True),
        sa.Column("entity_type",sa.String(40),nullable=False),
        sa.Column("registering_authority",sa.String(32),nullable=False),
        sa.Column("jurisdiction_province",sa.String(32),nullable=True),
        sa.Column("registered_address",sa.String(500),nullable=False),
        sa.Column("district",sa.String(100),nullable=True),
        sa.Column("business_activity",sa.String(500),nullable=False),
        sa.Column("email",sa.String(254),nullable=False),
        sa.Column("phone",sa.String(32),nullable=True),
        sa.Column("status",sa.String(24),nullable=False),
        sa.Column("applicant_reference",sa.String(120),nullable=False),
        sa.Column("data_classification",sa.String(20),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_business_registry_businesses_registration_number","business_registry_businesses",["registration_number"],unique=True)
    op.create_index("ix_business_registry_businesses_entity_type","business_registry_businesses",["entity_type"])
    op.create_index("ix_business_registry_businesses_registering_authority","business_registry_businesses",["registering_authority"])
    op.create_index("ix_business_registry_businesses_jurisdiction_province","business_registry_businesses",["jurisdiction_province"])
    op.create_index("ix_business_registry_businesses_status","business_registry_businesses",["status"])
    op.create_index("ix_business_registry_name_normalized","business_registry_businesses",["name_normalized"])
    op.create_index("ix_business_registry_status_authority","business_registry_businesses",["status","registering_authority"])
    op.create_table("business_registry_owners",
        sa.Column("owner_id",sa.String(36),primary_key=True),
        sa.Column("business_id",sa.String(36),sa.ForeignKey("business_registry_businesses.business_id",ondelete="CASCADE"),nullable=False),
        sa.Column("full_name",sa.String(160),nullable=False),
        sa.Column("identity_reference",sa.String(80),nullable=False),
        sa.Column("role",sa.String(32),nullable=False),
        sa.Column("ownership_percent",sa.Integer(),nullable=False),
        sa.Column("is_beneficial_owner",sa.Boolean(),nullable=False))
    op.create_index("ix_business_registry_owners_business_id","business_registry_owners",["business_id"])
    op.create_table("business_registry_events",
        sa.Column("event_id",sa.String(36),primary_key=True),
        sa.Column("business_id",sa.String(36),sa.ForeignKey("business_registry_businesses.business_id"),nullable=False),
        sa.Column("event_type",sa.String(48),nullable=False),
        sa.Column("previous_status",sa.String(24),nullable=True),
        sa.Column("new_status",sa.String(24),nullable=False),
        sa.Column("actor",sa.String(120),nullable=False),
        sa.Column("note",sa.Text(),nullable=True),
        sa.Column("occurred_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_business_registry_events_business_id","business_registry_events",["business_id"])

def downgrade():
    op.drop_table("business_registry_events")
    op.drop_table("business_registry_owners")
    op.drop_table("business_registry_businesses")
