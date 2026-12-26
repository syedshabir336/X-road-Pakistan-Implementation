"""Add managed registrar credentials with expiry and revocation."""
from alembic import op
import sqlalchemy as sa

revision = "br_0006_registrar_credentials"
down_revision = "br_0005_owner_snapshots"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "business_registry_registrar_credentials",
        sa.Column("credential_id", sa.String(36), primary_key=True),
        sa.Column("registrar_id", sa.String(120), nullable=False),
        sa.Column("authority", sa.String(32), nullable=False),
        sa.Column("province", sa.String(32), nullable=True),
        sa.Column("roles", sa.JSON(), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.String(120), nullable=True),
        sa.Column("created_by", sa.String(120), nullable=False),
    )
    op.create_index(
        "ix_business_registry_registrar_credentials_registrar_id",
        "business_registry_registrar_credentials", ["registrar_id"]
    )

def downgrade():
    op.drop_table("business_registry_registrar_credentials")
