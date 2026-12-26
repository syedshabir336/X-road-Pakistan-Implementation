"""Retain the pre-change owner list for each ownership revision."""
from alembic import op
import sqlalchemy as sa

revision = "br_0005_owner_snapshots"
down_revision = "br_0004_share_capital"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("business_registry_ownership_changes", sa.Column("previous_owners", sa.JSON(), nullable=True))
    op.execute("UPDATE business_registry_ownership_changes SET previous_owners = '[]' WHERE previous_owners IS NULL")
    with op.batch_alter_table("business_registry_ownership_changes") as batch_op:
        batch_op.alter_column("previous_owners", existing_type=sa.JSON(), nullable=False)

def downgrade():
    op.drop_column("business_registry_ownership_changes", "previous_owners")
