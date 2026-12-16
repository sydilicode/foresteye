"""preserve extra forestry fields on tree records

Revision ID: d7f1a2b3c456
Revises: c6d8e0f1a234
Create Date: 2026-08-08 18:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "d7f1a2b3c456"
down_revision: str | Sequence[str] | None = "c6d8e0f1a234"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trees", sa.Column("extra_data", sa.JSON(), server_default="{}", nullable=False))


def downgrade() -> None:
    op.drop_column("trees", "extra_data")
