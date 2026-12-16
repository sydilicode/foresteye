"""add geo files and drone flights

Revision ID: a1b2c3d4e5f7
Revises: f1a2b3c4d5e6
Create Date: 2026-10-01
"""

from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "geo_files",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("plot_id", sa.String(length=36), sa.ForeignKey("plots.id", ondelete="SET NULL"), index=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False, unique=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=False),
        sa.Column("uploaded_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "drone_flights",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("plot_id", sa.String(length=36), sa.ForeignKey("plots.id", ondelete="SET NULL"), index=True),
        sa.Column("flight_code", sa.String(length=80), nullable=False),
        sa.Column("flight_date", sa.Date()),
        sa.Column("drone_model", sa.String(length=120), nullable=False),
        sa.Column("sensor_type", sa.String(length=60), nullable=False),
        sa.Column("pilot", sa.String(length=80), nullable=False),
        sa.Column("weather", sa.String(length=160), nullable=False),
        sa.Column("takeoff_time", sa.String(length=20), nullable=False),
        sa.Column("landing_time", sa.String(length=20), nullable=False),
        sa.Column("duration_minutes", sa.Integer()),
        sa.Column("altitude_m", sa.Float()),
        sa.Column("speed_ms", sa.Float()),
        sa.Column("gsd_cm", sa.Float()),
        sa.Column("forward_overlap_pct", sa.Float()),
        sa.Column("side_overlap_pct", sa.Float()),
        sa.Column("area_ha", sa.Float()),
        sa.Column("image_count", sa.Integer()),
        sa.Column("route_point_count", sa.Integer()),
        sa.Column("takeoff_longitude", sa.Float()),
        sa.Column("takeoff_latitude", sa.Float()),
        sa.Column("landing_longitude", sa.Float()),
        sa.Column("landing_latitude", sa.Float()),
        sa.Column("route_summary", sa.Text(), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=False),
        sa.Column("geo_file_id", sa.String(length=36), sa.ForeignKey("geo_files.id", ondelete="SET NULL"), index=True),
        sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("drone_flights")
    op.drop_table("geo_files")
