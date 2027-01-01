"""Merge migration heads and store route monitoring state."""
from alembic import op
import sqlalchemy as sa

revision = "d6e4f1a2b903"
down_revision = ("c4d8e2a71f90", "f2a7c9d1e604")
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("trips", sa.Column("route_monitor_state", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("trips", "route_monitor_state")
