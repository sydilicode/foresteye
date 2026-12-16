"""add import observation fields

Revision ID: 8d4e1f2a7c91
Revises: f765277b52d0
Create Date: 2026-08-08 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "8d4e1f2a7c91"
down_revision: str | Sequence[str] | None = "f765277b52d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("validation_issues", sa.Column("source_row_number", sa.Integer(), nullable=True))
    op.add_column("tree_observations", sa.Column("stand_volume", sa.Numeric(14, 3), nullable=True))
    op.add_column("tree_observations", sa.Column("harvest_status", sa.String(40), server_default="", nullable=False))
    op.add_column("tree_observations", sa.Column("disaster_type", sa.String(80), server_default="", nullable=False))
    op.add_column("tree_observations", sa.Column("disaster_degree", sa.String(80), server_default="", nullable=False))
    op.add_column("tree_observations", sa.Column("disaster_part", sa.String(80), server_default="", nullable=False))


def downgrade() -> None:
    op.drop_column("tree_observations", "disaster_part")
    op.drop_column("tree_observations", "disaster_degree")
    op.drop_column("tree_observations", "disaster_type")
    op.drop_column("tree_observations", "harvest_status")
    op.drop_column("tree_observations", "stand_volume")
    op.drop_column("validation_issues", "source_row_number")
