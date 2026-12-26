"""Add current share capital fields to business records."""
from alembic import op
import sqlalchemy as sa

revision = "br_0004_share_capital"
down_revision = "br_0003_ownership"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("business_registry_businesses", sa.Column("authorized_share_capital", sa.Integer(), nullable=True))
    op.add_column("business_registry_businesses", sa.Column("paid_up_share_capital", sa.Integer(), nullable=True))
    op.add_column("business_registry_businesses", sa.Column("currency", sa.String(3), nullable=False, server_default="PKR"))

def downgrade():
    op.drop_column("business_registry_businesses", "currency")
    op.drop_column("business_registry_businesses", "paid_up_share_capital")
    op.drop_column("business_registry_businesses", "authorized_share_capital")
