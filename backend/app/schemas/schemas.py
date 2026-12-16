from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=128)


class UserOut(ORMModel):
    id: str
    username: str
    real_name: str
    organization: str
    status: str
    role: str


class ProjectCreate(BaseModel):
    project_code: str = Field(min_length=2, max_length=80)
    project_name: str = Field(min_length=2, max_length=160)
    survey_type: str = "固定样地复测"
    organization: str = ""
    province: str = ""
    city: str = ""
    county: str = ""
    start_date: date | None = None
    end_date: date | None = None


class ProjectUpdate(ProjectCreate):
    pass


class PlotCreate(BaseModel):
    plot_code: str = Field(min_length=1, max_length=80)
    forest_farm: str = ""
    compartment: str = ""
    subcompartment: str = ""
    longitude: Decimal | None = None
    latitude: Decimal | None = None
    altitude: Decimal | None = None
    slope: Decimal | None = None
    aspect: str = ""
    slope_position: str = ""
    plot_area: Decimal | None = None
    forest_origin: str = "天然林"
    dominant_species: str = ""
    stand_age: int | None = None
    canopy_density: Decimal | None = None
    survey_date: date | None = None

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not Decimal("-180") <= value <= Decimal("180"):
            raise ValueError("经度必须在 -180 到 180 之间")
        return value

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not Decimal("-90") <= value <= Decimal("90"):
            raise ValueError("纬度必须在 -90 到 90 之间")
        return value


class PlotUpdate(PlotCreate):
    pass


class TreeCreate(BaseModel):
    record_number: str = ""
    tree_code: str = Field(min_length=1, max_length=80)
    species_code: str = ""
    species_name: str = Field(min_length=1, max_length=100)
    tag_code: str = ""
    position_x: Decimal | None = None
    position_y: Decimal | None = None
    first_survey_date: date | None = None
    current_status: str = "活立木"


class TreeUpdate(BaseModel):
    record_number: str | None = None
    tree_code: str | None = None
    species_code: str | None = None
    species_name: str | None = None
    tag_code: str | None = None
    position_x: Decimal | None = None
    position_y: Decimal | None = None
    current_status: str | None = None
    change_reason: str = Field(min_length=2, max_length=500)


class ObservationInput(BaseModel):
    survey_date: date
    diameter_at_breast_height: Decimal
    tree_height: Decimal
    crown_width: Decimal | None = None
    crown_width_east_west: Decimal | None = None
    crown_width_north_south: Decimal | None = None
    crown_base_height: Decimal | None = None
    stand_volume: Decimal | None = None
    tree_age: int | None = None
    harvest_status: str = ""
    disaster_type: str = ""
    disaster_degree: str = ""
    disaster_part: str = ""
    health_status: str = "健康"
    tree_status: str = "活立木"
    measurement_method: str = "地面实测"
    anomaly_reason: str = ""
    notes: str = ""
    extra_data: dict[str, Any] = Field(default_factory=dict)
    source_type: str = "manual"


class ObservationUpdate(ObservationInput):
    change_reason: str = Field(min_length=2, max_length=500)


class ObservationBatchDateRequest(BaseModel):
    """批量给台账中选中的正式或无日期导入观测设置调查日期。"""

    observation_ids: list[str] = Field(default_factory=list, max_length=5000)
    pending_tree_ids: list[str] = Field(default_factory=list, max_length=5000)
    survey_date: date
    change_reason: str = Field(default="数据台账批量设置调查日期", min_length=2, max_length=500)


class FieldValidationRequest(BaseModel):
    tree_id: str | None = None
    field_name: str
    value: Any = None
    record: dict[str, Any] = Field(default_factory=dict)
    previous_record: dict[str, Any] | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class RecordValidationRequest(BaseModel):
    tree_id: str | None = None
    record: dict[str, Any]
    previous_record: dict[str, Any] | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class IssueResolveRequest(BaseModel):
    resolution_type: Literal["confirmed_correct", "corrected", "ignored_with_reason", "resolved"]
    resolution_reason: str = Field(min_length=2, max_length=500)


class BatchResolveRequest(BaseModel):
    issue_ids: list[str] = Field(min_length=1, max_length=500)
    resolution_type: Literal["confirmed_correct", "corrected", "ignored_with_reason", "resolved"]
    resolution_reason: str = Field(min_length=2, max_length=500)


class BatchDeleteRequest(BaseModel):
    issue_ids: list[str] = Field(min_length=1, max_length=500)


class TreeBatchDeleteRequest(BaseModel):
    tree_ids: list[str] = Field(min_length=1, max_length=5000)


class TreeBatchNumberRequest(BaseModel):
    tree_ids: list[str] = Field(default_factory=list, max_length=5000)
    plot_id: str | None = None
    start_number: int = Field(default=1, ge=0, le=999999999)
    step: int = Field(default=1, ge=1, le=999999999)
    change_reason: str = Field(default="数据台账批量设置编号", min_length=2, max_length=500)


class DeleteAllIssuesRequest(BaseModel):
    project_id: str | None = None
    severity: Literal["ERROR", "HIGH_RISK", "WARNING", "INFO"] | None = None


class ReviewRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: str = ""


class RuleInput(BaseModel):
    rule_code: str
    rule_name: str
    category: str
    target_field: str
    applicable_species: list[str] = Field(default_factory=list)
    applicable_region: list[str] = Field(default_factory=list)
    applicable_forest_origin: list[str] = Field(default_factory=list)
    condition_expression: dict[str, Any]
    severity: Literal["INFO", "WARNING", "HIGH_RISK", "ERROR"]
    message_template: str
    suggestion_template: str = ""
    block_submission: bool = False
    require_reason: bool = False
    enabled: bool = True
    priority: int = 100
    version: int = 1
    effective_date: date | None = None
    expiry_date: date | None = None


class MappingInput(BaseModel):
    mapping: dict[str, str]


class BatchUpdateInput(BaseModel):
    row_ids: list[str] = Field(default_factory=list)
    field_name: str
    operation: Literal["set", "divide", "multiply", "apply_suggestion"]
    value: Any = None
    reason: str = Field(min_length=2, max_length=500)


FORMULA_FIELDS = {
    "diameter_at_breast_height",
    "tree_height",
    "crown_width_east_west",
    "crown_width_north_south",
    "crown_base_height",
    "tree_age",
}


class FormulaInput(BaseModel):
    formula_code: str = Field(min_length=2, max_length=80)
    formula_name: str = Field(min_length=2, max_length=160)
    standard_number: str = Field(min_length=1, max_length=100)
    standard_version: str = Field(min_length=1, max_length=40)
    applicable_region: list[str] = Field(default_factory=list)
    applicable_species: list[str] = Field(default_factory=list)
    forest_origin: str = ""
    formula_type: Literal["one_variable", "two_variable", "multi_variable"]
    required_fields: list[str] = Field(min_length=1)
    expression: str = Field(min_length=1, max_length=500)
    parameters: dict[str, Decimal] = Field(default_factory=dict)
    dbh_min: Decimal | None = None
    dbh_max: Decimal | None = None
    height_min: Decimal | None = None
    height_max: Decimal | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    rounding_rule: Literal["none", "decimal_3", "decimal_4", "decimal_6"] = "decimal_4"
    result_unit: Literal["m3"] = "m3"
    source_document: str = Field(min_length=2, max_length=255)

    @field_validator("required_fields")
    @classmethod
    def validate_required_fields(cls, value: list[str]) -> list[str]:
        invalid = set(value) - FORMULA_FIELDS
        if invalid:
            raise ValueError(f"不支持的输入字段：{', '.join(sorted(invalid))}")
        if len(value) != len(set(value)):
            raise ValueError("所需输入字段不能重复")
        return value


class FormulaReviewRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: str = Field(min_length=2, max_length=500)


class FormulaRetireRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class FormulaTestRequest(BaseModel):
    expression: str = Field(min_length=1, max_length=500)
    required_fields: list[str] = Field(min_length=1)
    parameters: dict[str, Decimal] = Field(default_factory=dict)
    inputs: dict[str, Decimal]
    rounding_rule: Literal["none", "decimal_3", "decimal_4", "decimal_6"] = "decimal_4"


class FormulaCalculationRequest(BaseModel):
    formula_id: str | None = None
    confirm_out_of_range: bool = False


class FormulaBatchCalculationRequest(BaseModel):
    formula_id: str | None = None
    confirm_out_of_range: bool = False


class BasicCalculationRequest(BaseModel):
    formula_code: str = Field(min_length=2, max_length=80)
    plot_id: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    observation_mode: Literal["latest", "all"] = "latest"
    observation_ids: list[str] | None = None
    include_dead: bool = False
    species_name: str | None = None
    tree_code: str | None = None
    survey_date_from: date | None = None
    survey_date_to: date | None = None


class DroneFlightRequest(BaseModel):
    project_id: str | None = None
    plot_id: str | None = None
    flight_code: str = Field(default="", max_length=80)
    flight_date: date | None = None
    drone_model: str = Field(default="", max_length=120)
    sensor_type: str = Field(default="可见光", max_length=60)
    pilot: str = Field(default="", max_length=80)
    weather: str = Field(default="", max_length=160)
    takeoff_time: str = Field(default="", max_length=20)
    landing_time: str = Field(default="", max_length=20)
    duration_minutes: int | None = None
    altitude_m: float | None = None
    speed_ms: float | None = None
    gsd_cm: float | None = None
    forward_overlap_pct: float | None = None
    side_overlap_pct: float | None = None
    area_ha: float | None = None
    image_count: int | None = None
    route_point_count: int | None = None
    takeoff_longitude: float | None = None
    takeoff_latitude: float | None = None
    landing_longitude: float | None = None
    landing_latitude: float | None = None
    route_summary: str = ""
    remarks: str = ""
    geo_file_id: str | None = None
