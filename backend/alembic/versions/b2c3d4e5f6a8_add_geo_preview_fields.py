"""geo_files 增加大影像预览字段

Revision ID: b2c3d4e5f6a8
Revises: a1b2c3d4e5f7
Create Date: 2026-10-01
"""

from alembic import op
import sqlalchemy as sa


revision = "b2c3d4e5f6a8"
down_revision = "a1b2c3d4e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("geo_files", sa.Column("preview_ready", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("geo_files", sa.Column("preview_bounds", sa.JSON()))
    op.add_column("geo_files", sa.Column("preview_epsg", sa.Integer()))
    op.add_column("geo_files", sa.Column("image_width", sa.Integer()))
    op.add_column("geo_files", sa.Column("image_height", sa.Integer()))


def downgrade() -> None:
    op.drop_column("geo_files", "image_height")
    op.drop_column("geo_files", "image_width")
    op.drop_column("geo_files", "preview_epsg")
    op.drop_column("geo_files", "preview_bounds")
    op.drop_column("geo_files", "preview_ready")
