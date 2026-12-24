"""Add route geometry and version."""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "a71c9e4d2b60"
down_revision: Union[str, Sequence[str], None] = "9d3c7a1b5e20"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("routes", sa.Column("geometry", sa.JSON(), nullable=True))
    op.add_column("routes", sa.Column("geometry_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("routes", "geometry_version")
    op.drop_column("routes", "geometry")
