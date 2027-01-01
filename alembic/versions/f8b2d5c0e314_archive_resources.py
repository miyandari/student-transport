"""Archive services, routes and stations without deleting history."""
from alembic import op
import sqlalchemy as sa

revision = "f8b2d5c0e314"
down_revision = "e7a1c4b9d203"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("services", "routes", "stations"):
        op.add_column(table, sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    for table in ("stations", "routes", "services"):
        op.drop_column(table, "deleted_at")
