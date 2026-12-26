"""Persist failed civil-registry login attempts and lockout windows.

Revision ID: 0003_login_throttle
Revises: 0002_civil_security
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_login_throttle"
down_revision = "0002_civil_security"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "balochistan_civil_login_throttles",
        sa.Column("username_key", sa.String(120), primary_key=True),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("balochistan_civil_login_throttles")
