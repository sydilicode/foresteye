"""add indexes used by large plot ledgers

Revision ID: f1a2b3c4d5e6
Revises: e8f2a3b4c567
Create Date: 2026-08-13 00:00:00.000000
"""

from collections.abc import Sequence

from alembic import op


revision: str = "f1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "e8f2a3b4c567"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_tree_plot_record_number", "trees", ["plot_id", "record_number"])
    op.create_index("ix_tree_plot_species", "trees", ["plot_id", "species_name"])
    op.create_index("ix_observation_tree_date", "tree_observations", ["tree_id", "survey_date"])


def downgrade() -> None:
    op.drop_index("ix_observation_tree_date", table_name="tree_observations")
    op.drop_index("ix_tree_plot_species", table_name="trees")
    op.drop_index("ix_tree_plot_record_number", table_name="trees")
