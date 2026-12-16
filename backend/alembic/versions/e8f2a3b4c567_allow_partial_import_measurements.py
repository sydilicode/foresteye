"""allow partial imported observations

Revision ID: e8f2a3b4c567
Revises: d7f1a2b3c456
Create Date: 2026-08-12 15:00:00.000000
"""

from collections.abc import Sequence

from alembic import op


revision: str = "e8f2a3b4c567"
down_revision: str | Sequence[str] | None = "d7f1a2b3c456"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tree_observations") as batch_op:
        batch_op.alter_column("diameter_at_breast_height", nullable=True)
        batch_op.alter_column("tree_height", nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("tree_observations") as batch_op:
        batch_op.alter_column("diameter_at_breast_height", nullable=False)
        batch_op.alter_column("tree_height", nullable=False)
