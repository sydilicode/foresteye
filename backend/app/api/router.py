import csv
import io
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from openpyxl import Workbook
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.basic_calculations.service import BasicCalculationService
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError, BusinessValidationError, ConflictError, NotFoundError
from app.core.security import create_token, decode_token, verify_password
from app.formula_engine.service import FormulaService
from app.geo_engine.service import GeoService
from app.import_engine.service import ImportService
from app.models.models import (
    DataChangeLog,
    Project,
    RevokedToken,
    SpeciesDictionary,
    User,
    ValidationIssue,
    ValidationRule,
)
from app.recognition_engine.service import RecognitionService
from app.repositories.domain import DomainRepository
from app.schemas.schemas import (
    BasicCalculationRequest,
    BatchDeleteRequest,
    BatchResolveRequest,
    BatchUpdateInput,
    DeleteAllIssuesRequest,
    DroneFlightRequest,
    FieldValidationRequest,
    FormulaBatchCalculationRequest,
    FormulaCalculationRequest,
    FormulaInput,
    FormulaRetireRequest,
    FormulaReviewRequest,
    FormulaTestRequest,
    IssueResolveRequest,
    LoginRequest,
    MappingInput,
    ObservationBatchDateRequest,
    ObservationInput,
    ObservationUpdate,
    PlotCreate,
    PlotUpdate,
    ProjectCreate,
    ProjectUpdate,
    RecordValidationRequest,
    ReviewRequest,
    RuleInput,
    TreeBatchDeleteRequest,
    TreeBatchNumberRequest,
    TreeCreate,
    TreeUpdate,
)
from app.services.domain_service import DomainService, model_dict
from app.services.drone_service import DroneFlightService
from app.validation_engine.engine import ValidationEngine

router = APIRouter()


def envelope(data: Any, request: Request | None = None) -> dict[str, Any]:
    return {
        "data": data,
        "meta": {
            "request_id": getattr(request.state, "request_id", None) if request else None,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    }


def user_data(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "real_name": user.real_name,
        "organization": user.organization,
        "status": user.status,
        "role": user.role.code,
        "role_name": user.role.name,
    }


def calculation_data(calculation: Any) -> dict[str, Any]:
    data = model_dict(calculation)
    data["result"] = str(calculation.result)
    return data


@router.post("/auth/login")
def login(payload: LoginRequest, response: Response, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not verify_password(payload.password, user.password_hash) or user.status != "active":
        raise AppError("用户名或密码错误", "INVALID_CREDENTIALS", 401)
    access_token = create_token(user.id, user.role.code)
    refresh_token = create_token(user.id, user.role.code, "refresh")
    response.set_cookie(
        "forestry_refresh_token",
        refresh_token,
        httponly=True,
        secure=get_settings().environment == "production",
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/api/auth",
    )
    return envelope({"access_token": access_token, "token_type": "bearer", "user": user_data(user)}, request)


@router.post("/auth/refresh")
def refresh(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("forestry_refresh_token")
    if not token:
        raise AppError("刷新令牌缺失", "UNAUTHORIZED", 401)
    try:
        payload = decode_token(token, "refresh")
    except Exception as exc:
        raise AppError("登录状态已失效", "UNAUTHORIZED", 401) from exc
    jti = payload.get("jti")
    if not jti or db.get(RevokedToken, jti):
        raise AppError("登录状态已失效", "UNAUTHORIZED", 401)
    user = db.scalar(select(User).where(User.id == payload.get("sub"), User.status == "active"))
    if not user:
        raise AppError("账号不存在或已停用", "UNAUTHORIZED", 401)
    return envelope({"access_token": create_token(user.id, user.role.code), "token_type": "bearer"}, request)


@router.post("/auth/logout")
def logout(response: Response, request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("forestry_refresh_token")
    if token:
        try:
            payload = decode_token(token, "refresh")
        except Exception:
            payload = None
        if payload and payload.get("jti"):
            now = datetime.now(UTC)
            if not db.get(RevokedToken, payload["jti"]):
                db.add(
                    RevokedToken(
                        jti=payload["jti"],
                        expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
                        revoked_at=now,
                    )
                )
            # 顺带清理已过期的吊销记录，避免表无限增长
            db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
            db.commit()
    response.delete_cookie("forestry_refresh_token", path="/api/auth")
    return envelope({"logged_out": True}, request)


@router.get("/auth/me")
def me(request: Request, user: User = Depends(get_current_user)):
    return envelope(user_data(user), request)


@router.get("/dashboard")
def dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(DomainRepository(db).dashboard(user), request)


@router.get("/projects")
def list_projects(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope([model_dict(item) for item in DomainService(db).list_projects(user)], request)


@router.post("/projects", status_code=201)
def create_project(payload: ProjectCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).create_project(payload, user)), request)


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = DomainService(db).delete_project(project_id, user, request.client.host if request.client else "")
    return envelope(model_dict(project), request)


@router.put("/projects/{project_id}")
def update_project(project_id: str, payload: ProjectUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).update_project(project_id, payload, user, request.client.host if request.client else "")), request)


@router.get("/projects/{project_id}")
def get_project(project_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).get_project(project_id, user)), request)


@router.get("/projects/{project_id}/plots")
def list_plots(project_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope([model_dict(item) for item in DomainService(db).list_plots(project_id, user)], request)


@router.post("/projects/{project_id}/plots", status_code=201)
def create_plot(project_id: str, payload: PlotCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).create_plot(project_id, payload, user)), request)


@router.delete("/plots/{plot_id}")
def delete_plot(plot_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plot = DomainService(db).delete_plot(plot_id, user, request.client.host if request.client else "")
    return envelope(model_dict(plot), request)


@router.put("/plots/{plot_id}")
def update_plot(plot_id: str, payload: PlotUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).update_plot(plot_id, payload, user, request.client.host if request.client else "")), request)


@router.get("/plots/{plot_id}/trees")
def list_trees(
    plot_id: str,
    request: Request,
    search: str = Query("", max_length=80),
    sort_by: str = Query("tree_code", pattern="^(record_number|tree_code|survey_date)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(DomainService(db).list_trees(plot_id, user, search, sort_by, sort_order), request)


@router.get("/plots/{plot_id}/observation-rows")
def list_observation_rows(
    plot_id: str,
    request: Request,
    search: str = Query("", max_length=80),
    species_name: str = Query("", max_length=100),
    sort_by: str = Query("tree_code", pattern="^(record_number|tree_code|survey_date)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    page: int | None = Query(None, ge=1, le=100000),
    per_page: int | None = Query(None, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if (page is None) != (per_page is None):
        raise BusinessValidationError("page 和 per_page 必须同时提供")
    return envelope(DomainService(db).list_observation_rows(plot_id, user, search, species_name, sort_by, sort_order, page, per_page), request)


@router.get("/plots/{plot_id}/observation-rows/locator")
def locate_observation_row(
    plot_id: str,
    request: Request,
    tree_id: str = Query(..., min_length=1, max_length=36),
    sort_by: str = Query("tree_code", pattern="^(record_number|tree_code|survey_date)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    per_page: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(
        DomainService(db).locate_observation_row(plot_id, user, tree_id, sort_by, sort_order, per_page),
        request,
    )


@router.get("/plots/{plot_id}/map-data")
def plot_map_data(
    plot_id: str,
    request: Request,
    search: str = Query("", max_length=80),
    species_name: str = Query("", max_length=100),
    tree_code: str = Query("", max_length=80),
    survey_date_from: date | None = Query(None),
    survey_date_to: date | None = Query(None),
    sort_by: str = Query("tree_code", pattern="^(record_number|tree_code|species_name)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(DomainService(db).plot_map_data(plot_id, user, search, species_name, tree_code, survey_date_from, survey_date_to, sort_by, sort_order), request)


EXPORT_HEADERS = [
    ("record_number", "编号"),
    ("tree_code", "单木号"),
    ("species_name", "树种"),
    ("survey_date", "调查日期"),
    ("diameter_at_breast_height", "胸径(cm)"),
    ("tree_height", "树高(m)"),
    ("crown_base_height", "枝下高(m)"),
    ("crown_width_east_west", "东西冠径(m)"),
    ("crown_width_north_south", "南北冠径(m)"),
    ("crown_width", "冠幅(m)"),
    ("position_x", "X坐标"),
    ("position_y", "Y坐标"),
    ("tree_status", "林木状态"),
    ("stand_volume", "蓄积量"),
    ("harvest_status", "是否采伐"),
    ("disaster_degree", "受灾害程度"),
    ("disaster_type", "灾害种类"),
    ("disaster_part", "灾害部位"),
    ("health_status", "健康状态"),
    ("tag_code", "挂牌号"),
    ("plot_code", "样地号"),
    ("review_status", "审核状态"),
    ("notes", "备注"),
]


def _export_headers(rows: list[dict[str, Any]]) -> list[tuple[str, str]]:
    extras: list[str] = []
    for row in rows:
        for key in (row.get("extra_data") or {}):
            if key not in extras:
                extras.append(key)
    return [*EXPORT_HEADERS, *[(f"__extra__{key}", key) for key in extras]]


def _export_cell(row: dict[str, Any], key: str) -> Any:
    if key.startswith("__extra__"):
        return (row.get("extra_data") or {}).get(key.removeprefix("__extra__"))
    return row.get(key)


def _export_rows(plot_id: str, db: Session, user: User) -> tuple[str, list[dict[str, Any]]]:
    service = DomainService(db)
    plot = service.repo.plot(plot_id, user)
    if not plot:
        raise NotFoundError("样地")
    rows = []
    for tree in service.list_observation_rows(plot_id, user, sort_by="record_number", sort_order="asc"):
        observation = tree.get("latest_observation") or {}
        rows.append(
            {
                "plot_code": plot.plot_code,
                "record_number": tree.get("record_number"),
                "tree_code": tree.get("tree_code"),
                "species_name": tree.get("species_name"),
                "tag_code": tree.get("tag_code"),
                "position_x": tree.get("position_x"),
                "position_y": tree.get("position_y"),
                "survey_date": observation.get("survey_date"),
                "diameter_at_breast_height": observation.get("diameter_at_breast_height"),
                "tree_height": observation.get("tree_height"),
                "crown_width": observation.get("crown_width"),
                "crown_width_east_west": observation.get("crown_width_east_west"),
                "crown_width_north_south": observation.get("crown_width_north_south"),
                "crown_base_height": observation.get("crown_base_height"),
                "stand_volume": observation.get("stand_volume"),
                "health_status": observation.get("health_status"),
                "tree_status": observation.get("tree_status") or tree.get("current_status"),
                "harvest_status": observation.get("harvest_status"),
                "disaster_type": observation.get("disaster_type"),
                "disaster_degree": observation.get("disaster_degree"),
                "disaster_part": observation.get("disaster_part"),
                "review_status": observation.get("review_status"),
                "notes": observation.get("notes"),
                "extra_data": {**(tree.get("extra_data") or {}), **(observation.get("extra_data") or {})},
            }
        )
    return plot.plot_code, rows


def _export_value(value: Any) -> Any:
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


@router.get("/exports/plots/{plot_id}.xlsx")
def export_plot_xlsx(plot_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plot_code, rows = _export_rows(plot_id, db, user)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "单木台账"
    export_headers = _export_headers(rows)
    sheet.append([label for _, label in export_headers])
    for row in rows:
        sheet.append([_export_cell(row, key) for key, _ in export_headers])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 10), 24)
        sheet.column_dimensions[column[0].column_letter].width = width
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    filename = quote(f"{plot_code}-单木台账.xlsx")
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.get("/exports/plots/{plot_id}.csv")
def export_plot_csv(plot_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plot_code, rows = _export_rows(plot_id, db, user)
    export_headers = _export_headers(rows)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([label for _, label in export_headers])
    for row in rows:
        writer.writerow([_export_value(_export_cell(row, key)) for key, _ in export_headers])
    content = io.BytesIO(buffer.getvalue().encode("utf-8-sig"))
    filename = quote(f"{plot_code}-单木台账.csv")
    return StreamingResponse(
        content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.post("/plots/{plot_id}/trees", status_code=201)
def create_tree(plot_id: str, payload: TreeCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).create_tree(plot_id, payload, user)), request)


@router.post("/trees/batch-delete")
def batch_delete_trees(payload: TreeBatchDeleteRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    deleted = DomainService(db).delete_trees(
        payload.tree_ids,
        user,
        request.client.host if request.client else "",
    )
    return envelope({"deleted": deleted}, request)


@router.post("/trees/batch-number")
def batch_update_tree_numbers(
    payload: TreeBatchNumberRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = DomainService(db).batch_update_tree_numbers(
        payload,
        user,
        request.client.host if request.client else "",
    )
    return envelope(result, request)


@router.get("/trees/{tree_id}")
def get_tree(tree_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).get_tree(tree_id, user)), request)


@router.put("/trees/{tree_id}")
def update_tree(tree_id: str, payload: TreeUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).update_tree(tree_id, payload, user, request.client.host if request.client else "")), request)


@router.delete("/trees/{tree_id}")
def delete_tree(
    tree_id: str,
    request: Request,
    reason: str = "快速删除录错单木",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tree = DomainService(db).delete_tree(tree_id, user, request.client.host if request.client else "", reason)
    return envelope(model_dict(tree), request)


@router.get("/trees/{tree_id}/history")
def tree_history(tree_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(DomainService(db).history_view(tree_id, user), request)


@router.post("/trees/{tree_id}/observations", status_code=201)
def create_observation(tree_id: str, payload: ObservationInput, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    observation, findings = DomainService(db).create_observation(tree_id, payload, user)
    return envelope({"observation": model_dict(observation), "findings": findings}, request)


@router.put("/observations/{observation_id}")
def update_observation(observation_id: str, payload: ObservationUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = ObservationInput(**payload.model_dump(exclude={"change_reason"}))
    observation, findings = DomainService(db).update_observation(
        observation_id, data, user, payload.change_reason, request.client.host if request.client else ""
    )
    return envelope({"observation": model_dict(observation), "findings": findings}, request)


@router.post("/observations/batch-date")
def batch_update_observation_date(
    payload: ObservationBatchDateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = DomainService(db).batch_update_observation_date(
        payload,
        user,
        request.client.host if request.client else "",
    )
    return envelope(result, request)


@router.post("/observations/{observation_id}/submit")
def submit_observation(observation_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).submit_observation(observation_id, user)), request)


@router.post("/observations/{observation_id}/review")
def review_observation(observation_id: str, payload: ReviewRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(DomainService(db).review_observation(observation_id, payload, user)), request)


@router.post("/validation/field")
def validate_field(payload: FieldValidationRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.tree_id:
        findings = DomainService(db).validate_for_tree(payload.tree_id, {**payload.record, payload.field_name: payload.value}, user)
        findings = [item for item in findings if item["field_name"] in {payload.field_name, "record"}]
    else:
        findings = [item.to_dict() for item in ValidationEngine().validate_field(payload.field_name, payload.value, payload.record, payload.previous_record, payload.context)]
    return envelope({"passed": not any(item["severity"] == "ERROR" for item in findings), "findings": findings}, request)


@router.post("/validation/record")
def validate_record(payload: RecordValidationRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    findings = (
        DomainService(db).validate_for_tree(payload.tree_id, payload.record, user)
        if payload.tree_id
        else [item.to_dict() for item in ValidationEngine().validate_record(payload.record, payload.previous_record, payload.context)]
    )
    return envelope({"passed": not any(item["severity"] == "ERROR" for item in findings), "findings": findings}, request)


@router.post("/validation/batch")
def validate_batch(payload: list[RecordValidationRequest], request: Request, user: User = Depends(get_current_user)):
    engine = ValidationEngine()
    results = [[item.to_dict() for item in engine.validate_record(entry.record, entry.previous_record, entry.context)] for entry in payload]
    return envelope(results, request)


@router.get("/validation/issues")
def list_issues(
    request: Request,
    severity: str | None = None,
    status: str = "pending",
    project_id: str | None = None,
    page: int | None = Query(None, ge=1),
    per_page: int | None = Query(None, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if (page is None) != (per_page is None):
        raise BusinessValidationError("page 和 per_page 必须同时提供")
    repo = DomainRepository(db)
    project_ids = repo.accessible_projects_query(user).with_only_columns(Project.id)
    filters = [ValidationIssue.project_id.in_(project_ids)]
    if severity:
        filters.append(ValidationIssue.severity == severity)
    if status:
        filters.append(ValidationIssue.status == status)
    if project_id:
        filters.append(ValidationIssue.project_id == project_id)
    query = select(ValidationIssue).where(*filters).order_by(ValidationIssue.created_at.desc())
    if page is None or per_page is None:
        # Preserve the original list response for existing API consumers.
        return envelope([model_dict(item) for item in db.scalars(query)], request)
    total = int(db.scalar(select(func.count(ValidationIssue.id)).where(*filters)) or 0)
    items = list(db.scalars(query.offset((page - 1) * per_page).limit(per_page)))
    return envelope(
        {
            "items": [model_dict(item) for item in items],
            "total": total,
            "page": page,
            "per_page": per_page,
        },
        request,
    )


def resolve_issue_record(issue: ValidationIssue, payload: IssueResolveRequest, user: User) -> None:
    issue.status = payload.resolution_type
    issue.resolution_type = payload.resolution_type
    issue.resolution_reason = payload.resolution_reason
    issue.resolved_by = user.id
    issue.resolved_at = datetime.now(UTC)


@router.post("/validation/issues/{issue_id}/resolve")
def resolve_issue(issue_id: str, payload: IssueResolveRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    issue = db.scalar(select(ValidationIssue).where(ValidationIssue.id == issue_id))
    if not issue or not DomainRepository(db).project(issue.project_id, user):
        raise NotFoundError("校验问题")
    resolve_issue_record(issue, payload, user)
    db.commit()
    return envelope(model_dict(issue), request)


@router.post("/validation/issues/batch-resolve")
def batch_resolve_issues(payload: BatchResolveRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    issues = list(db.scalars(select(ValidationIssue).where(ValidationIssue.id.in_(payload.issue_ids))))
    resolved = 0
    for issue in issues:
        if not DomainRepository(db).project(issue.project_id, user):
            continue
        resolve_issue_record(issue, IssueResolveRequest(**payload.model_dump(exclude={"issue_ids"})), user)
        resolved += 1
    db.commit()
    return envelope({"resolved": resolved}, request)


@router.post("/validation/issues/batch-delete")
def batch_delete_issues(payload: BatchDeleteRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    issues = list(db.scalars(select(ValidationIssue).where(ValidationIssue.id.in_(payload.issue_ids))))
    deleted = 0
    for issue in issues:
        if not DomainRepository(db).project(issue.project_id, user):
            continue
        issue.status = "deleted"
        issue.resolution_type = "deleted"
        issue.resolution_reason = "批量删除异常记录"
        issue.resolved_by = user.id
        issue.resolved_at = datetime.now(UTC)
        deleted += 1
    db.commit()
    return envelope({"deleted": deleted}, request)


@router.post("/validation/issues/delete-all")
def delete_all_issues(payload: DeleteAllIssuesRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    repo = DomainRepository(db)
    project_ids = repo.accessible_projects_query(user).with_only_columns(Project.id)
    query = select(ValidationIssue).where(
        ValidationIssue.project_id.in_(project_ids),
        ValidationIssue.status == "pending",
    )
    if payload.project_id:
        query = query.where(ValidationIssue.project_id == payload.project_id)
    if payload.severity:
        query = query.where(ValidationIssue.severity == payload.severity)
    issues = list(db.scalars(query))
    deleted_at = datetime.now(UTC)
    for issue in issues:
        issue.status = "deleted"
        issue.resolution_type = "deleted"
        issue.resolution_reason = "删除全部异常记录"
        issue.resolved_by = user.id
        issue.resolved_at = deleted_at
    db.commit()
    return envelope({"deleted": len(issues)}, request)


@router.post("/imports", status_code=201)
async def create_import(
    request: Request,
    project_id: str = Form(...),
    plot_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = await ImportService(db).create(project_id, plot_id, file, user)
    return envelope(model_dict(batch), request)


@router.post("/imports/paste", status_code=201)
async def create_paste_import(
    request: Request,
    project_id: str = Form(...),
    plot_id: str = Form(...),
    text: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = await ImportService(db).create_from_text(project_id, plot_id, text, user)
    return envelope(model_dict(batch), request)


@router.post("/recognition-tasks", status_code=201)
async def create_recognition_task(
    request: Request,
    project_id: str = Form(...),
    plot_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await RecognitionService(db).create(project_id, plot_id, file, user)
    return envelope(model_dict(task), request)


@router.get("/recognition-tasks")
def list_recognition_tasks(
    request: Request,
    project_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tasks = RecognitionService(db).list(user, project_id, status)
    return envelope([model_dict(item) for item in tasks], request)


@router.get("/recognition-tasks/{task_id}")
def get_recognition_task(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(model_dict(RecognitionService(db).get(task_id, user)), request)


@router.get("/recognition-tasks/{task_id}/preview")
def preview_recognition_task(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = RecognitionService(db).get(task_id, user)
    return envelope(task.extracted_rows[:100], request)


@router.post("/recognition-tasks/{task_id}/retry")
def retry_recognition_task(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(model_dict(RecognitionService(db).retry(task_id, user)), request)


@router.post("/recognition-tasks/{task_id}/to-import")
def recognition_to_import(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(model_dict(RecognitionService(db).to_import(task_id, user)), request)


@router.get("/imports/{batch_id}")
def get_import(batch_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    batch = DomainRepository(db).batch(batch_id, user)
    if not batch:
        raise NotFoundError("导入批次")
    return envelope(model_dict(batch), request)


@router.get("/imports/{batch_id}/preview")
def import_preview(
    batch_id: str,
    request: Request,
    page: int | None = Query(None, ge=1, le=100000),
    per_page: int | None = Query(None, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if (page is None) != (per_page is None):
        raise BusinessValidationError("page 和 per_page 必须同时提供")
    result = ImportService(db).preview(batch_id, user, page, per_page)
    if isinstance(result, dict):
        result["items"] = [model_dict(item) for item in result["items"]]
        return envelope(result, request)
    return envelope([model_dict(item) for item in result], request)


@router.post("/imports/{batch_id}/mapping")
def import_mapping(batch_id: str, payload: MappingInput, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(ImportService(db).set_mapping(batch_id, payload.mapping, user)), request)


@router.post("/imports/{batch_id}/validate")
def validate_import(batch_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(ImportService(db).validate(batch_id, user)), request)


@router.get("/imports/{batch_id}/issues")
def import_issues(
    batch_id: str,
    request: Request,
    severity: str | None = None,
    page: int | None = Query(None, ge=1),
    per_page: int | None = Query(None, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if (page is None) != (per_page is None):
        raise BusinessValidationError("page 和 per_page 必须同时提供")
    result = ImportService(db).issues(batch_id, user, severity, page, per_page)
    if isinstance(result, dict):
        result["items"] = [model_dict(item) for item in result["items"]]
        return envelope(result, request)
    return envelope([model_dict(item) for item in result], request)


@router.post("/imports/{batch_id}/batch-update")
def import_batch_update(batch_id: str, payload: BatchUpdateInput, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    count = ImportService(db).batch_update(
        batch_id, payload.row_ids, payload.field_name, payload.operation, payload.value, payload.reason, user
    )
    return envelope({"updated_rows": count, "requires_revalidation": True}, request)


@router.post("/imports/{batch_id}/commit")
def commit_import(batch_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope(model_dict(ImportService(db).commit(batch_id, user)), request)


@router.get("/formulas")
def list_formulas(
    request: Request,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(
        [model_dict(item) for item in FormulaService(db).list_formulas(status)], request
    )


@router.post("/formulas", status_code=201)
def create_formula(
    payload: FormulaInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    return envelope(model_dict(FormulaService(db).create(payload, user)), request)


@router.put("/formulas/{formula_id}")
def update_formula(
    formula_id: str,
    payload: FormulaInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    return envelope(model_dict(FormulaService(db).update(formula_id, payload, user)), request)


@router.post("/formulas/{formula_id}/submit")
def submit_formula(
    formula_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    return envelope(model_dict(FormulaService(db).submit(formula_id)), request)


@router.post("/formulas/{formula_id}/review")
def review_formula(
    formula_id: str,
    payload: FormulaReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    return envelope(
        model_dict(FormulaService(db).review(formula_id, payload.action, payload.reason, user)),
        request,
    )


@router.post("/formulas/{formula_id}/retire")
def retire_formula(
    formula_id: str,
    payload: FormulaRetireRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    return envelope(
        model_dict(FormulaService(db).retire(formula_id, payload.reason, user)), request
    )


@router.post("/formulas/test")
def test_formula_definition(
    payload: FormulaTestRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("expert", "admin")),
):
    result = FormulaService(db).test(
        payload.expression,
        payload.required_fields,
        payload.parameters,
        payload.inputs,
        payload.rounding_rule,
    )
    return envelope({"result": str(result), "result_unit": "m3"}, request)


@router.post("/observations/{observation_id}/formula-preview")
def preview_formula_calculation(
    observation_id: str,
    payload: FormulaCalculationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    preview = FormulaService(db).preview(observation_id, payload.formula_id, user)
    return envelope(
        {
            "formula": model_dict(preview["formula"]),
            "observation": model_dict(preview["observation"]),
            "tree": model_dict(preview["tree"]),
            "inputs": preview["inputs"],
            "warnings": preview["warnings"],
            "result": str(preview["result"]),
            "result_unit": preview["result_unit"],
        },
        request,
    )


@router.post("/observations/{observation_id}/calculate-volume")
def calculate_observation_volume(
    observation_id: str,
    payload: FormulaCalculationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    calculation = FormulaService(db).calculate(
        observation_id, payload.formula_id, payload.confirm_out_of_range, user
    )
    return envelope(calculation_data(calculation), request)


@router.get("/observations/{observation_id}/calculations")
def list_observation_calculations(
    observation_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(
        [
            calculation_data(item)
            for item in FormulaService(db).calculations(observation_id, user)
        ],
        request,
    )


@router.post("/plots/{plot_id}/calculate-volumes")
def calculate_plot_volumes(
    plot_id: str,
    payload: FormulaBatchCalculationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(
        FormulaService(db).calculate_plot(
            plot_id, payload.formula_id, payload.confirm_out_of_range, user
        ),
        request,
    )


@router.get("/basic-calculations/catalog")
def list_basic_calculation_catalog(
    request: Request,
    search: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=60),
    user: User = Depends(get_current_user),
):
    return envelope(BasicCalculationService.catalog(search, category), request)


@router.post("/basic-calculations/calculate")
def calculate_basic_data(
    payload: BasicCalculationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = BasicCalculationService(db).calculate(
        payload.formula_code,
        user,
        payload.plot_id,
        payload.inputs,
        payload.observation_mode,
        payload.observation_ids,
        payload.include_dead,
        payload.species_name,
        payload.tree_code,
        payload.survey_date_from,
        payload.survey_date_to,
    )
    return envelope(result, request)


@router.get("/validation-rules")
def list_rules(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope([model_dict(item) for item in db.scalars(select(ValidationRule).order_by(ValidationRule.priority))], request)


@router.post("/validation-rules", status_code=201)
def create_rule(payload: RuleInput, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("expert", "admin"))):
    try:
        ValidationEngine().validate_expression(payload.condition_expression)
    except ValueError as exc:
        raise BusinessValidationError(str(exc)) from exc
    rule = ValidationRule(**payload.model_dump(), created_by=user.id)
    db.add(rule)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise ConflictError("规则编码已存在") from exc
    db.refresh(rule)
    return envelope(model_dict(rule), request)


@router.put("/validation-rules/{rule_id}")
def update_rule(rule_id: str, payload: RuleInput, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("expert", "admin"))):
    rule = db.get(ValidationRule, rule_id)
    if not rule:
        raise NotFoundError("校验规则")
    try:
        ValidationEngine().validate_expression(payload.condition_expression)
    except ValueError as exc:
        raise BusinessValidationError(str(exc)) from exc
    for field, value in payload.model_dump().items():
        setattr(rule, field, value)
    db.commit()
    return envelope(model_dict(rule), request)


@router.post("/validation-rules/{rule_id}/{action}")
def toggle_rule(rule_id: str, action: str, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("expert", "admin"))):
    if action not in {"enable", "disable"}:
        raise NotFoundError("规则操作")
    rule = db.get(ValidationRule, rule_id)
    if not rule:
        raise NotFoundError("校验规则")
    rule.enabled = action == "enable"
    db.commit()
    return envelope(model_dict(rule), request)


@router.post("/validation-rules/test")
def test_rule(payload: dict[str, Any], request: Request, user: User = Depends(require_roles("expert", "admin"))):
    expression = payload.get("condition_expression") or {}
    try:
        matched = ValidationEngine().evaluate_expression(
            expression, payload.get("record") or {}, payload.get("previous_record") or {}, payload.get("context") or {}
        )
    except ValueError as exc:
        raise BusinessValidationError(str(exc)) from exc
    return envelope({"valid": True, "matched": matched}, request)


@router.get("/species")
def list_species(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return envelope([model_dict(item) for item in db.scalars(select(SpeciesDictionary).where(SpeciesDictionary.enabled.is_(True)).order_by(SpeciesDictionary.standard_name))], request)


@router.get("/audit-logs")
def audit_logs(
    request: Request,
    record_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer", "expert", "project_manager", "tutor")),
):
    query = select(DataChangeLog)
    if record_id:
        query = query.where(DataChangeLog.record_id == record_id)
    items = list(db.scalars(query.order_by(DataChangeLog.changed_at.desc()).limit(200)))
    return envelope([model_dict(item) for item in items], request)


@router.post("/geo-files", status_code=201)
async def upload_geo_file(
    request: Request,
    project_id: str = Form(...),
    file: UploadFile = File(...),
    note: str = Form(default=""),
    plot_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    geo_file = await GeoService(db).create(project_id, file, user, note=note, plot_id=plot_id)
    return envelope(model_dict(geo_file), request)


@router.get("/geo-files")
def list_geo_files(
    request: Request,
    project_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = GeoService(db).list(user, project_id)
    return envelope([model_dict(item) for item in items], request)


@router.get("/geo-files/{geo_file_id}/download")
def download_geo_file(
    geo_file_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    geo_file, path, media_type = GeoService(db).open_path(geo_file_id, user)
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Access-Control-Expose-Headers": "X-Geo-Kind", "X-Geo-Kind": geo_file.kind},
    )


@router.get("/geo-files/{geo_file_id}/preview")
def preview_geo_file(
    geo_file_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    path = GeoService(db).open_preview(geo_file_id, user)
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/geo-files/{geo_file_id}")
def delete_geo_file(
    geo_file_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    GeoService(db).delete(geo_file_id, user)
    return envelope({"deleted": True}, request)


@router.get("/drone-flights")
def list_drone_flights(
    request: Request,
    project_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = DroneFlightService(db).list(user, project_id)
    return envelope([model_dict(item) for item in items], request)


@router.post("/drone-flights", status_code=201)
def create_drone_flight(
    request: Request,
    payload: DroneFlightRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flight = DroneFlightService(db).create(payload.model_dump(), user)
    return envelope(model_dict(flight), request)


@router.post("/drone-flights/import")
async def import_drone_flights(
    request: Request,
    project_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await DroneFlightService(db).import_excel(project_id, file, user)
    return envelope(result, request)


@router.get("/drone-flights/{flight_id}")
def get_drone_flight(
    flight_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return envelope(model_dict(DroneFlightService(db).get(flight_id, user)), request)


@router.put("/drone-flights/{flight_id}")
def update_drone_flight(
    flight_id: str,
    request: Request,
    payload: DroneFlightRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    flight = DroneFlightService(db).update(flight_id, payload.model_dump(exclude_unset=True), user)
    return envelope(model_dict(flight), request)


@router.delete("/drone-flights/{flight_id}")
def delete_drone_flight(
    flight_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    DroneFlightService(db).delete(flight_id, user)
    return envelope({"deleted": True}, request)
