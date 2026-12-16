"""backfill source column location for existing import issues

Revision ID: b5c1d8e9f203
Revises: a7e2b9c4d611
Create Date: 2026-08-08 17:20:00.000000
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "b5c1d8e9f203"
down_revision: str | Sequence[str] | None = "a7e2b9c4d611"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    issues = conn.execute(
        sa.text(
            """
            SELECT id, import_batch_id, source_row_number, field_name
            FROM validation_issues
            WHERE import_batch_id IS NOT NULL
              AND source_row_number IS NOT NULL
              AND source_column_number IS NULL
            """
        )
    ).mappings()
    for issue in issues:
        batch = conn.execute(
            sa.text("SELECT mapping FROM import_batches WHERE id = :batch_id"),
            {"batch_id": issue["import_batch_id"]},
        ).scalar()
        if not batch:
            continue
        try:
            mapping = json.loads(batch) if isinstance(batch, str) else batch
        except json.JSONDecodeError:
            continue
        source_name = next((source for source, target in mapping.items() if target == issue["field_name"]), None)
        if not source_name:
            continue
        raw_data = conn.execute(
            sa.text(
                "SELECT raw_data FROM import_rows WHERE batch_id = :batch_id AND source_row_number = :row_number"
            ),
            {"batch_id": issue["import_batch_id"], "row_number": issue["source_row_number"]},
        ).scalar()
        try:
            keys = list(json.loads(raw_data).keys()) if isinstance(raw_data, str) else list((raw_data or {}).keys())
            column_number = keys.index(source_name) + 1
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
        conn.execute(
            sa.text(
                "UPDATE validation_issues SET source_column_number = :column_number, source_column_name = :column_name WHERE id = :issue_id"
            ),
            {"column_number": column_number, "column_name": source_name, "issue_id": issue["id"]},
        )


def downgrade() -> None:
    # The previous migration owns these nullable columns; keep their values on downgrade.
    pass
