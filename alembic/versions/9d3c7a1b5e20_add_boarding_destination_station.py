"""Add destination station to boarding requests.

Revision ID: 9d3c7a1b5e20
Revises: 1881a4d6b546, f2a7c9d1e604
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "9d3c7a1b5e20"
down_revision: Union[str, Sequence[str], None] = (
    "1881a4d6b546",
    "f2a7c9d1e604",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "boarding_requests",
        sa.Column("alighting_station_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_boarding_requests_alighting_station_id",
        "boarding_requests",
        ["alighting_station_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_boarding_requests_alighting_station_id_stations",
        "boarding_requests",
        "stations",
        ["alighting_station_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_boarding_requests_alighting_station_id_positive",
        "boarding_requests",
        "alighting_station_id IS NULL OR alighting_station_id > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_boarding_requests_alighting_station_id_positive",
        "boarding_requests",
        type_="check",
    )
    op.drop_constraint(
        "fk_boarding_requests_alighting_station_id_stations",
        "boarding_requests",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_boarding_requests_alighting_station_id",
        table_name="boarding_requests",
    )
    op.drop_column("boarding_requests", "alighting_station_id")
