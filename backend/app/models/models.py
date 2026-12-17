from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Role(Base, TimestampMixin):
    __tablename__ = "roles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    real_name: Mapped[str] = mapped_column(String(80), nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), index=True, nullable=False)
    organization: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    role: Mapped[Role] = relationship(lazy="joined")


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    project_name: Mapped[str] = mapped_column(String(160), nullable=False)
    survey_type: Mapped[str] = mapped_column(String(80), default="固定样地复测", nullable=False)
    organization: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    province: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    county: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProjectMember(Base, TimestampMixin):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    responsibility: Mapped[str] = mapped_column(String(80), default="data_entry", nullable=False)


class Plot(Base, TimestampMixin):
    __tablename__ = "plots"
    __table_args__ = (UniqueConstraint("project_id", "plot_code", name="uq_project_plot_code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    plot_code: Mapped[str] = mapped_column(String(80), nullable=False)
    forest_farm: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    compartment: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    subcompartment: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    altitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    slope: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    aspect: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    slope_position: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    plot_area: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    forest_origin: Mapped[str] = mapped_column(String(40), default="天然林", nullable=False)
    dominant_species: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    stand_age: Mapped[int | None]
    canopy_density: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    survey_date: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Tree(Base, TimestampMixin):
    __tablename__ = "trees"
    __table_args__ = (
        UniqueConstraint("plot_id", "tree_code", name="uq_plot_tree_code"),
        Index("ix_tree_plot_record_number", "plot_id", "record_number"),
        Index("ix_tree_plot_species", "plot_id", "species_name"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plot_id: Mapped[str] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True, nullable=False)
    record_number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    tree_code: Mapped[str] = mapped_column(String(80), nullable=False)
    species_code: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    species_name: Mapped[str] = mapped_column(String(100), nullable=False)
    tag_code: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    position_x: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    position_y: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    first_survey_date: Mapped[date | None] = mapped_column(Date)
    current_status: Mapped[str] = mapped_column(String(40), default="活立木", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class TreeObservation(Base, TimestampMixin):
    __tablename__ = "tree_observations"
    __table_args__ = (
        UniqueConstraint("tree_id", "survey_date", name="uq_tree_observation_date"),
        Index("ix_observation_status_date", "review_status", "survey_date"),
        Index("ix_observation_tree_date", "tree_id", "survey_date"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tree_id: Mapped[str] = mapped_column(ForeignKey("trees.id", ondelete="CASCADE"), index=True, nullable=False)
    survey_date: Mapped[date] = mapped_column(Date, nullable=False)
    diameter_at_breast_height: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    tree_height: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    crown_width_east_west: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    crown_width_north_south: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    crown_width: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    crown_base_height: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    stand_volume: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    tree_age: Mapped[int | None]
    health_status: Mapped[str] = mapped_column(String(40), default="健康", nullable=False)
    tree_status: Mapped[str] = mapped_column(String(40), default="活立木", nullable=False)
    measurement_method: Mapped[str] = mapped_column(String(80), default="地面实测", nullable=False)
    harvest_status: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    disaster_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    disaster_degree: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    disaster_part: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    surveyor_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    source_file_id: Mapped[str | None] = mapped_column(ForeignKey("source_files.id", ondelete="SET NULL"), index=True)
    source_row_number: Mapped[int | None]
    recognition_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    review_status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False)
    anomaly_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extra_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class SourceFile(Base, TimestampMixin):
    __tablename__ = "source_files"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(nullable=False)
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    parse_status: Mapped[str] = mapped_column(String(30), default="uploaded", nullable=False)
    parse_result_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class ImportBatch(Base, TimestampMixin):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    plot_id: Mapped[str] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[str] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="preview", nullable=False)
    total_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    success_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    warning_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecognitionTask(Base, TimestampMixin):
    __tablename__ = "recognition_tasks"
    __table_args__ = (Index("ix_recognition_status_created", "status", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    plot_id: Mapped[str] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[str] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"), index=True)
    import_batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL"), unique=True, index=True
    )
    parser_type: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    provider: Mapped[str] = mapped_column(String(60), default="local", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(default=0, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    extracted_rows: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    raw_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportRow(Base, TimestampMixin):
    __tablename__ = "import_rows"
    __table_args__ = (UniqueConstraint("batch_id", "source_row_number", name="uq_batch_source_row"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), index=True)
    source_row_number: Mapped[int] = mapped_column(nullable=False)
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    normalized_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    issue_count: Mapped[int] = mapped_column(default=0, nullable=False)
    imported_record_id: Mapped[str | None] = mapped_column(String(36))


class ValidationRule(Base, TimestampMixin):
    __tablename__ = "validation_rules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    rule_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    rule_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    target_field: Mapped[str] = mapped_column(String(80), nullable=False)
    applicable_species: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    applicable_region: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    applicable_forest_origin: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    condition_expression: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    message_template: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    block_submission: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_reason: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(default=100, nullable=False)
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)


class ValidationIssue(Base):
    __tablename__ = "validation_issues"
    __table_args__ = (Index("ix_issue_status_severity", "status", "severity"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    plot_id: Mapped[str | None] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True)
    tree_id: Mapped[str | None] = mapped_column(ForeignKey("trees.id", ondelete="CASCADE"), index=True)
    observation_id: Mapped[str | None] = mapped_column(ForeignKey("tree_observations.id", ondelete="CASCADE"), index=True)
    import_batch_id: Mapped[str | None] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), index=True)
    source_row_number: Mapped[int | None]
    source_column_number: Mapped[int | None]
    source_column_name: Mapped[str | None] = mapped_column(String(160))
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("validation_rules.id", ondelete="SET NULL"), index=True)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    original_value: Mapped[str | None] = mapped_column(Text)
    current_value: Mapped[str | None] = mapped_column(Text)
    historical_value: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    issue_message: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    suggested_value: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    resolution_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    resolution_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DataChangeLog(Base):
    __tablename__ = "data_change_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    table_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    record_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    change_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    changed_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    source_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)


class SpeciesDictionary(Base, TimestampMixin):
    __tablename__ = "species_dictionary"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    species_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    standard_name: Mapped[str] = mapped_column(String(100), nullable=False)
    scientific_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    genus: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MappingTemplate(Base, TimestampMixin):
    __tablename__ = "mapping_templates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True, index=True)
    mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class FormulaDefinition(Base, TimestampMixin):
    __tablename__ = "formula_definitions"
    __table_args__ = (
        UniqueConstraint("formula_code", "standard_version", name="uq_formula_code_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    formula_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    formula_name: Mapped[str] = mapped_column(String(160), nullable=False)
    standard_number: Mapped[str] = mapped_column(String(100), nullable=False)
    standard_version: Mapped[str] = mapped_column(String(40), nullable=False)
    applicable_region: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    applicable_species: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    forest_origin: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    formula_type: Mapped[str] = mapped_column(String(30), nullable=False)
    required_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    expression: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    dbh_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dbh_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    height_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    height_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    rounding_rule: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    result_unit: Mapped[str] = mapped_column(String(20), default="m3", nullable=False)
    source_document: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    review_status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    review_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FormulaCalculation(Base):
    __tablename__ = "formula_calculations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    observation_id: Mapped[str] = mapped_column(ForeignKey("tree_observations.id", ondelete="CASCADE"), index=True)
    formula_id: Mapped[str] = mapped_column(ForeignKey("formula_definitions.id", ondelete="RESTRICT"), index=True)
    formula_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_values: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    result: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    result_unit: Mapped[str] = mapped_column(String(20), default="m3", nullable=False)
    applicability_warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    calculation_status: Mapped[str] = mapped_column(String(30), default="calculated", nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    calculated_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)


class GeoFile(Base, TimestampMixin):
    """遥感影像/矢量图上传文件：raster 为 GeoTIFF，vector 为打包 shapefile 的 zip。"""

    __tablename__ = "geo_files"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    plot_id: Mapped[str | None] = mapped_column(ForeignKey("plots.id", ondelete="SET NULL"), index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="raster")
    file_size: Mapped[int] = mapped_column(nullable=False)
    note: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    preview_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preview_bounds: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    preview_epsg: Mapped[int | None]
    image_width: Mapped[int | None]
    image_height: Mapped[int | None]


class DroneFlight(Base, TimestampMixin):
    """无人机外业航次记录：航线、参数、传感器与关联影像。"""

    __tablename__ = "drone_flights"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    plot_id: Mapped[str | None] = mapped_column(ForeignKey("plots.id", ondelete="SET NULL"), index=True)
    flight_code: Mapped[str] = mapped_column(String(80), nullable=False)
    flight_date: Mapped[date | None] = mapped_column(Date)
    drone_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    sensor_type: Mapped[str] = mapped_column(String(60), default="可见光", nullable=False)
    pilot: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    weather: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    takeoff_time: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    landing_time: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    duration_minutes: Mapped[int | None]
    altitude_m: Mapped[float | None]
    speed_ms: Mapped[float | None]
    gsd_cm: Mapped[float | None]
    forward_overlap_pct: Mapped[float | None]
    side_overlap_pct: Mapped[float | None]
    area_ha: Mapped[float | None]
    image_count: Mapped[int | None]
    route_point_count: Mapped[int | None]
    takeoff_longitude: Mapped[float | None]
    takeoff_latitude: Mapped[float | None]
    landing_longitude: Mapped[float | None]
    landing_latitude: Mapped[float | None]
    route_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    remarks: Mapped[str] = mapped_column(Text, default="", nullable=False)
    geo_file_id: Mapped[str | None] = mapped_column(ForeignKey("geo_files.id", ondelete="SET NULL"), index=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class RevokedToken(Base):
    """已注销的刷新令牌（jti 黑名单），随数据库共享，多进程部署同样生效。"""

    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
