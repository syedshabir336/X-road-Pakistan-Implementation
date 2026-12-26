"""Add database-backed civil users, multi-role assignments and revocable API keys.

Revision ID: 0002_civil_security
Revises: 0001_civil_registry
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_civil_security"
down_revision = "0001_civil_registry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "balochistan_civil_users",
        sa.Column("user_id", sa.String(36), primary_key=True),
        sa.Column("username", sa.String(120), nullable=False, unique=True),
        sa.Column("subject", sa.String(160), nullable=False, unique=True),
        sa.Column("password_salt", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("district_code", sa.String(24), nullable=True),
        sa.Column("office_code", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("username", "subject", "is_active", "district_code", "office_code"):
        op.create_index(f"ix_balochistan_civil_users_{column}", "balochistan_civil_users", [column])

    op.create_table(
        "balochistan_civil_user_roles",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("balochistan_civil_users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(48), primary_key=True),
    )

    op.create_table(
        "balochistan_civil_api_keys",
        sa.Column("api_key_id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("balochistan_civil_users.user_id"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_balochistan_civil_api_keys_key_prefix", "balochistan_civil_api_keys", ["key_prefix"])
    op.create_index("ix_balochistan_civil_api_keys_is_active", "balochistan_civil_api_keys", ["is_active"])

    op.create_table(
        "balochistan_civil_api_key_roles",
        sa.Column("api_key_id", sa.String(36), sa.ForeignKey("balochistan_civil_api_keys.api_key_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(48), primary_key=True),
    )

    op.create_table(
        "balochistan_civil_security_audit",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("actor", sa.String(160), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("target", sa.String(160), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("actor", "event_type", "occurred_at"):
        op.create_index(f"ix_balochistan_civil_security_audit_{column}", "balochistan_civil_security_audit", [column])


def downgrade():
    for column in ("actor", "event_type", "occurred_at"):
        op.drop_index(f"ix_balochistan_civil_security_audit_{column}", table_name="balochistan_civil_security_audit")
    op.drop_table("balochistan_civil_security_audit")
    op.drop_table("balochistan_civil_api_key_roles")
    for column in ("key_prefix", "is_active"):
        op.drop_index(f"ix_balochistan_civil_api_keys_{column}", table_name="balochistan_civil_api_keys")
    op.drop_table("balochistan_civil_api_keys")
    op.drop_table("balochistan_civil_user_roles")
    for column in ("username", "subject", "is_active", "district_code", "office_code"):
        op.drop_index(f"ix_balochistan_civil_users_{column}", table_name="balochistan_civil_users")
    op.drop_table("balochistan_civil_users")
