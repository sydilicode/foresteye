"""activate formula management

Revision ID: f765277b52d0
Revises: b3e75e85271b
Create Date: 2026-08-03 13:46:28.027825
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f765277b52d0"
down_revision: str | Sequence[str] | None = "b3e75e85271b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "formula_calculations",
        sa.Column("result_unit", sa.String(length=20), server_default="m3", nullable=False),
    )
    op.add_column(
        "formula_calculations",
        sa.Column("applicability_warnings", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "formula_calculations",
        sa.Column("calculation_status", sa.String(length=30), server_default="calculated", nullable=False),
    )
    with op.batch_alter_table("formula_definitions") as batch_op:
        batch_op.add_column(sa.Column("formula_code", sa.String(length=80), nullable=True))
        batch_op.add_column(
            sa.Column("result_unit", sa.String(length=20), server_default="m3", nullable=False)
        )
        batch_op.add_column(sa.Column("review_reason", sa.Text(), server_default="", nullable=False))
        batch_op.add_column(sa.Column("created_by", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("reviewed_by", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(sa.text("UPDATE formula_definitions SET formula_code = 'LEGACY-' || id WHERE formula_code IS NULL"))
    with op.batch_alter_table("formula_definitions") as batch_op:
        batch_op.alter_column("formula_code", existing_type=sa.String(length=80), nullable=False)
        batch_op.create_index("ix_formula_definitions_created_by", ["created_by"], unique=False)
        batch_op.create_index("ix_formula_definitions_formula_code", ["formula_code"], unique=False)
        batch_op.create_index("ix_formula_definitions_reviewed_by", ["reviewed_by"], unique=False)
        batch_op.create_unique_constraint(
            "uq_formula_code_version", ["formula_code", "standard_version"]
        )
        batch_op.create_foreign_key(
            "fk_formula_definitions_reviewed_by_users",
            "users",
            ["reviewed_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_formula_definitions_created_by_users",
            "users",
            ["created_by"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("formula_definitions") as batch_op:
        batch_op.drop_constraint("fk_formula_definitions_created_by_users", type_="foreignkey")
        batch_op.drop_constraint("fk_formula_definitions_reviewed_by_users", type_="foreignkey")
        batch_op.drop_constraint("uq_formula_code_version", type_="unique")
        batch_op.drop_index("ix_formula_definitions_reviewed_by")
        batch_op.drop_index("ix_formula_definitions_formula_code")
        batch_op.drop_index("ix_formula_definitions_created_by")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by")
        batch_op.drop_column("created_by")
        batch_op.drop_column("review_reason")
        batch_op.drop_column("result_unit")
        batch_op.drop_column("formula_code")
    op.drop_column("formula_calculations", "calculation_status")
    op.drop_column("formula_calculations", "applicability_warnings")
    op.drop_column("formula_calculations", "result_unit")
