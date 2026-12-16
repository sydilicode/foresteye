"""add source column location to validation issues

Revision ID: a7e2b9c4d611
Revises: 8d4e1f2a7c91
Create Date: 2026-08-08 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "a7e2b9c4d611"
down_revision: str | Sequence[str] | None = "8d4e1f2a7c91"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("validation_issues", sa.Column("source_column_number", sa.Integer(), nullable=True))
    op.add_column("validation_issues", sa.Column("source_column_name", sa.String(160), nullable=True))


def downgrade() -> None:
    op.drop_column("validation_issues", "source_column_name")
    op.drop_column("validation_issues", "source_column_number")
