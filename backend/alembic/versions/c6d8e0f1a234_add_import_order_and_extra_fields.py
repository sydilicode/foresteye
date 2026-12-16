"""add import order fields and preserved extra forestry data

Revision ID: c6d8e0f1a234
Revises: b5c1d8e9f203
Create Date: 2026-08-08 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "c6d8e0f1a234"
down_revision: str | Sequence[str] | None = "b5c1d8e9f203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trees", sa.Column("record_number", sa.String(80), server_default="", nullable=False))
    op.add_column("tree_observations", sa.Column("crown_width", sa.Numeric(12, 3), nullable=True))
    op.add_column("tree_observations", sa.Column("extra_data", sa.JSON(), server_default="{}", nullable=False))


def downgrade() -> None:
    op.drop_column("tree_observations", "extra_data")
    op.drop_column("tree_observations", "crown_width")
    op.drop_column("trees", "record_number")
