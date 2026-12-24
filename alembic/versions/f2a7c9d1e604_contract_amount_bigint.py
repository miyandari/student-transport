"""Expand contract amount to BIGINT for large monetary values.

Revision ID: f2a7c9d1e604
Revises: b8e2f6a1d390
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f2a7c9d1e604"
down_revision: Union[str, Sequence[str], None] = "b8e2f6a1d390"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "contracts",
        "contract_amount",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=True,
        postgresql_using="contract_amount::bigint",
    )


def downgrade() -> None:
    op.alter_column(
        "contracts",
        "contract_amount",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="contract_amount::integer",
    )
