import hashlib
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BusinessValidationError, ConflictError, NotFoundError
from app.import_engine.parsers import SpreadsheetParser
from app.models.models import (
    DataChangeLog,
    ImportBatch,
    ImportRow,
    MappingTemplate,
    SourceFile,
    Tree,
    TreeObservation,
    User,
    ValidationIssue,
)
from app.repositories.domain import DomainRepository
from app.services.domain_service import DomainService
from app.validation_engine.engine import ValidationEngine, ValidationFinding

SURVEY_DATE_PRECISION_KEY = "__survey_date_precision"

FIELD_ALIASES = {
    "plot_code": ["样地号", "样地编号", "标准地号", "样方号", "plot", "plot_code"],
    "record_number": ["编号", "序号", "记录编号", "number", "record_number"],
    "tree_code": ["单木号", "新号", "树号", "树木号", "株号", "tree", "tree_code"],
    "species_name": ["树种", "树种名称", "species", "species_name"],
    "species_code": ["树种代码", "树种编号", "species_code"],
    "tag_code": ["挂牌号", "挂号", "标签号", "tag", "tag_code"],
    "diameter_at_breast_height": ["胸径", "dbh", "d", "胸高直径", "diameter_at_breast_height"],
    "tree_height": ["树高", "h", "全高", "tree_height"],
    "crown_width_east_west": ["东西冠径", "东西冠幅", "冠幅东西径", "ew冠幅", "crown_width_east_west"],
    "crown_width_north_south": ["南北冠径", "南北冠幅", "冠幅南北径", "ns冠幅", "crown_width_north_south"],
    "crown_width": ["冠幅", "平均冠幅", "冠幅均值", "crown_width"],
    "crown_base_height": ["枝下高", "crown_base_height"],
    "health_status": ["健康状态", "健康", "health_status"],
    "tree_status": ["林木状态", "树木状态", "是否死亡", "存活状态", "tree_status"],
    "survey_date": ["调查日期", "日期", "年份", "survey_date"],
    "position_x": ["X", "x", "X坐标", "横坐标", "东坐标", "position_x"],
    "position_y": ["Y", "y", "Y坐标", "纵坐标", "北坐标", "position_y"],
    "stand_volume": ["蓄积量", "蓄积", "材积", "立木蓄积", "volume", "stand_volume"],
    "harvest_status": ["是否采伐", "采伐情况", "采伐标记", "harvest_status"],
    "disaster_type": ["灾害情况", "灾害种类", "灾害类型", "灾害", "disaster_type"],
    "disaster_degree": ["受灾害程度", "受灾程度", "灾害程度", "程度", "disaster_degree"],
    "disaster_part": ["灾害部位", "部位", "disaster_part"],
    "notes": ["备注", "说明", "notes"],
}
REQUIRED_IMPORT_FIELDS = {"tree_code", "species_name"}
IMPORT_FIELD_ORDER = [
    "record_number",
    "tree_code",
    "species_name",
    "survey_date",
    "diameter_at_breast_height",
    "tree_height",
    "crown_base_height",
    "crown_width_east_west",
    "crown_width_north_south",
    "crown_width",
    "position_x",
    "position_y",
    "tree_status",
    "stand_volume",
    "harvest_status",
    "disaster_degree",
    "plot_code",
    "species_code",
    "tag_code",
    "health_status",
    "disaster_type",
    "disaster_part",
    "notes",
]
MEASUREMENT_FIELDS = {"diameter_at_breast_height", "tree_height"}
OPTIONAL_IMPORT_FIELDS = {"species_name", "survey_date", "diameter_at_breast_height", "tree_height"}
DEAD_MARKERS = {"na", "n/a", "null", "死亡", "死木", "枯死", "枯立木", "dead", "dead tree", "已死亡"}
ALLOWED_SUFFIXES = {".xlsx", ".csv"}
IMPORT_TREE_PREFIX = "导入-"


def json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


class ImportService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)
        self.engine = ValidationEngine()
        self.domain = DomainService(db)

    async def create(self, project_id: str, plot_id: str, upload: UploadFile, user: User) -> ImportBatch:
        project = self.repo.project(project_id, user)
        plot = self.repo.plot(plot_id, user)
        if not project or not plot or plot.project_id != project.id:
            raise NotFoundError("项目或样地")
        original_name = Path(upload.filename or "").name
        suffix = Path(original_name).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise BusinessValidationError("仅支持 .xlsx 和 .csv 文件")
        content = await upload.read()
        if len(content) > get_settings().max_upload_mb * 1024 * 1024:
            raise BusinessValidationError(f"文件不能超过 {get_settings().max_upload_mb} MB")
        rows = self._parse(content, suffix)
        if not rows:
            raise BusinessValidationError("文件中没有可导入的数据行")
        mapping = self.auto_mapping(list(rows[0].keys()))
        settings = get_settings()
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid4().hex}{suffix}"
        stored_path = settings.upload_dir.resolve() / stored_name
        if settings.upload_dir.resolve() not in stored_path.parents:
            raise BusinessValidationError("文件存储路径无效")
        stored_path.write_bytes(content)
        source = SourceFile(
            project_id=project_id,
            original_filename=original_name,
            stored_filename=stored_name,
            file_type=suffix.removeprefix("."),
            file_hash=hashlib.sha256(content).hexdigest(),
            file_size=len(content),
            uploaded_by=user.id,
            parse_status="parsed",
            parse_result_summary={"rows": len(rows), "headers": list(rows[0].keys())},
        )
        self.db.add(source)
        self.db.flush()
        batch = ImportBatch(
            project_id=project_id,
            plot_id=plot_id,
            source_file_id=source.id,
            total_rows=len(rows),
            mapping=mapping,
            created_by=user.id,
        )
        self.db.add(batch)
        self.db.flush()
        for row_number, row in enumerate(rows, start=2):
            self.db.add(
                ImportRow(
                    batch_id=batch.id,
                    source_row_number=row_number,
                    raw_data={str(key): json_value(value) for key, value in row.items()},
                )
            )
        self._upsert_mapping(project_id, mapping)
        self.db.commit()
        self.db.refresh(batch)
        return batch

    async def create_from_text(self, project_id: str, plot_id: str, text: str, user: User) -> ImportBatch:
        """从剪贴板文本创建导入批次，兼容 Excel 复制出的 TSV 数据。"""
        project = self.repo.project(project_id, user)
        plot = self.repo.plot(plot_id, user)
        if not project or not plot or plot.project_id != project.id:
            raise NotFoundError("项目或样地")
        if not text or not text.strip():
            raise BusinessValidationError("粘贴内容不能为空")
        content = text.encode("utf-8")
        if len(content) > get_settings().max_upload_mb * 1024 * 1024:
            raise BusinessValidationError(f"粘贴内容不能超过 {get_settings().max_upload_mb} MB")
        rows = self._expand_yearly_rows(SpreadsheetParser.parse_text(text))
        if not rows:
            raise BusinessValidationError("粘贴内容中没有可导入的数据行；请包含表头和数据")
        settings = get_settings()
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid4().hex}.txt"
        (settings.upload_dir.resolve() / stored_name).write_bytes(content)
        source = SourceFile(
            project_id=project_id,
            original_filename="剪贴板粘贴数据.txt",
            stored_filename=stored_name,
            file_type="txt",
            file_hash=hashlib.sha256(content).hexdigest(),
            file_size=len(content),
            uploaded_by=user.id,
            parse_status="parsed",
            parse_result_summary={"rows": len(rows), "headers": list(rows[0].keys()), "source": "clipboard"},
        )
        self.db.add(source)
        self.db.flush()
        mapping = self.auto_mapping(list(rows[0].keys()))
        batch = ImportBatch(project_id=project_id, plot_id=plot_id, source_file_id=source.id, total_rows=len(rows), mapping=mapping, created_by=user.id)
        self.db.add(batch)
        self.db.flush()
        for row_number, row in enumerate(rows, start=2):
            self.db.add(ImportRow(batch_id=batch.id, source_row_number=row_number, raw_data={str(key): json_value(value) for key, value in row.items()}))
        self._upsert_mapping(project_id, mapping)
        self.db.commit()
        self.db.refresh(batch)
        return batch

    def set_mapping(self, batch_id: str, mapping: dict[str, str], user: User) -> ImportBatch:
        batch = self._batch(batch_id, user)
        batch.mapping = mapping
        for row in self.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id)):
            row.normalized_data = {}
            row.status = "pending"
        self._upsert_mapping(batch.project_id, mapping)
        self.db.commit()
        return batch

    def create_from_rows(
        self,
        project_id: str,
        plot_id: str,
        source_file_id: str,
        rows: list[dict[str, Any]],
        user: User,
    ) -> ImportBatch:
        project = self.repo.project(project_id, user)
        plot = self.repo.plot(plot_id, user)
        source = self.db.get(SourceFile, source_file_id)
        if not project or not plot or plot.project_id != project.id:
            raise NotFoundError("项目或样地")
        if not source or source.project_id != project.id:
            raise NotFoundError("源文件")
        if not rows or not all(isinstance(row, dict) and row for row in rows):
            raise BusinessValidationError("识别结果中没有可转换的数据行")
        mapping = self.auto_mapping(list(rows[0].keys()))
        batch = ImportBatch(
            project_id=project_id,
            plot_id=plot_id,
            source_file_id=source_file_id,
            total_rows=len(rows),
            mapping=mapping,
            created_by=user.id,
        )
        self.db.add(batch)
        self.db.flush()
        for row_number, row in enumerate(rows, start=2):
            self.db.add(
                ImportRow(
                    batch_id=batch.id,
                    source_row_number=row_number,
                    raw_data={str(key): json_value(value) for key, value in row.items()},
                )
            )
        self._upsert_mapping(project_id, mapping)
        self.db.commit()
        self.db.refresh(batch)
        return batch

    def validate(self, batch_id: str, user: User) -> ImportBatch:
        batch = self._batch(batch_id, user)
        plot = self.repo.plot(batch.plot_id, user)
        if not plot:
            raise NotFoundError("样地")
        self.db.query(ValidationIssue).filter(ValidationIssue.import_batch_id == batch.id).delete(synchronize_session=False)
        error_rows = warning_rows = success_rows = 0
        rows = list(self.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.source_row_number)))
        seen_observations: set[tuple[str, str]] = set()
        batch_history: dict[str, list[tuple[date, dict[str, Any]]]] = {}
        settings = get_settings()
        for row in rows:
            if row.status in {"imported", "imported_no_observation"} and row.imported_record_id:
                success_rows += 1
                continue
            normalized = (
                dict(row.normalized_data)
                if row.status == "modified" and row.normalized_data
                else self._normalize(row.raw_data, batch.mapping, f"{IMPORT_TREE_PREFIX}{batch.id[:8]}-{row.source_row_number}")
            )
            tree_code = str(normalized.get("tree_code") or "")
            survey_date = str(normalized.get("survey_date") or "")[:10]
            survey_date_parsed = self.engine._date(survey_date)
            tree = self.db.scalar(select(Tree).where(Tree.plot_id == plot.id, Tree.tree_code == tree_code))
            previous_candidates: list[tuple[date, dict[str, Any]]] = []
            if tree and survey_date_parsed:
                previous_model = self.repo.previous_observation(tree.id, survey_date_parsed)
                if previous_model:
                    previous = {
                        key: json_value(getattr(previous_model, key))
                        for key in (
                            "survey_date",
                            "diameter_at_breast_height",
                            "tree_height",
                            "crown_width",
                            "crown_width_east_west",
                            "crown_width_north_south",
                            "crown_base_height",
                            "tree_status",
                        )
                    }
                    previous["species_name"] = tree.species_name
                    previous_date = self.engine._date(previous.get("survey_date"))
                    if previous_date:
                        previous_candidates.append((previous_date, previous))
            if survey_date_parsed:
                previous_candidates.extend(
                    (history_date, history_record)
                    for history_date, history_record in batch_history.get(tree_code.casefold(), [])
                    if history_date < survey_date_parsed
                )
            previous = max(previous_candidates, key=lambda item: item[0])[1] if previous_candidates else None
            findings = self.engine.validate_record(
                normalized,
                previous,
                {
                    "province": "",
                    "forest_origin": plot.forest_origin,
                    "dbh_annual_growth_limit": settings.dbh_annual_growth_limit,
                    "height_annual_growth_limit": settings.height_annual_growth_limit,
                    "allow_partial_import": True,
                },
            )
            findings = [
                item
                for item in findings
                if not (item.rule_code == "REQUIRED" and item.field_name in OPTIONAL_IMPORT_FIELDS)
            ]
            if tree_code.startswith(IMPORT_TREE_PREFIX):
                findings.append(ValidationFinding(False, "WARNING", "IMPORT_MISSING_TREE_CODE", "tree_code", "原始数据没有单木号，已按导入批次和源行生成可追踪编号；原始数据仍已导入台账。", tree_code, suggestion="如需规范单木号，可在台账中修改"))
            if normalized.get("species_name") in (None, ""):
                findings.append(ValidationFinding(False, "WARNING", "IMPORT_MISSING_SPECIES", "species_name", "原始数据没有树种，树种字段保持为空；原始数据仍已导入台账。", None, suggestion="可在台账中补充树种"))
            for field, label in (("survey_date", "调查日期"), ("diameter_at_breast_height", "胸径"), ("tree_height", "树高")):
                if normalized.get(field) in (None, "") and not self._is_dead_record(normalized):
                    findings.append(ValidationFinding(False, "WARNING", "IMPORT_MISSING_FIELD", field, f"原始数据缺少{label}，已保留为空；可先导入，后续在台账补录。", None, suggestion=f"请后续补录{label}"))
            if self._is_dead_record(normalized):
                dead_optional = MEASUREMENT_FIELDS | {"survey_date"}
                findings = [
                    item
                    for item in findings
                    if not (item.rule_code == "REQUIRED" and item.field_name in dead_optional)
                ]
            observation_key = (tree_code, survey_date)
            duplicate_existing_id = (
                self.db.scalar(
                    select(TreeObservation.id).where(
                        TreeObservation.tree_id == tree.id,
                        TreeObservation.survey_date == survey_date_parsed,
                    )
                )
                if tree and survey_date_parsed
                else None
            )
            duplicate_in_batch = bool(tree_code and survey_date_parsed and observation_key in seen_observations)
            if (duplicate_existing_id and (not tree or tree.deleted_at is None)) or duplicate_in_batch:
                row.normalized_data = {key: json_value(value) for key, value in normalized.items()}
                row.issue_count = 0
                row.status = "already_exists"
                row.imported_record_id = duplicate_existing_id or None
                success_rows += 1
                if tree_code and survey_date_parsed:
                    seen_observations.add(observation_key)
                continue
            if tree_code and survey_date_parsed:
                seen_observations.add(observation_key)
            if survey_date_parsed and tree_code:
                batch_history.setdefault(tree_code.casefold(), []).append(
                    (
                        survey_date_parsed,
                        {
                            "survey_date": survey_date,
                            "diameter_at_breast_height": normalized.get("diameter_at_breast_height"),
                            "tree_height": normalized.get("tree_height"),
                            "crown_width": normalized.get("crown_width"),
                            "crown_width_east_west": normalized.get("crown_width_east_west"),
                            "crown_width_north_south": normalized.get("crown_width_north_south"),
                            "crown_base_height": normalized.get("crown_base_height"),
                            "tree_status": normalized.get("tree_status"),
                            "species_name": normalized.get("species_name"),
                        },
                    )
                )
            row.normalized_data = {key: json_value(value) for key, value in normalized.items()}
            row.issue_count = len(findings)
            if any(item.severity == "ERROR" for item in findings):
                row.status = "error"
                error_rows += 1
            elif any(item.severity in {"HIGH_RISK", "WARNING"} for item in findings):
                row.status = "warning"
                warning_rows += 1
            else:
                row.status = "valid"
                success_rows += 1
            for item in findings:
                source_column_name = next(
                    (source for source, target in batch.mapping.items() if target == item.field_name),
                    None,
                )
                source_column_number = None
                if source_column_name is not None:
                    try:
                        source_column_number = list(row.raw_data.keys()).index(source_column_name) + 1
                    except ValueError:
                        source_column_number = None
                self.db.add(
                    ValidationIssue(
                        project_id=batch.project_id,
                        plot_id=batch.plot_id,
                        import_batch_id=batch.id,
                        source_row_number=row.source_row_number,
                        source_column_number=source_column_number,
                        source_column_name=source_column_name,
                        field_name=item.field_name,
                        current_value=str(item.current_value) if item.current_value is not None else None,
                        severity=item.severity,
                        issue_message=item.message,
                        suggestion=item.suggestion,
                        suggested_value=str(item.suggested_value) if item.suggested_value is not None else None,
                    )
                )
        batch.error_rows = error_rows
        batch.warning_rows = warning_rows
        batch.success_rows = success_rows
        batch.status = "validated"
        self.db.commit()
        return batch

    def commit(self, batch_id: str, user: User) -> ImportBatch:
        batch = self._batch(batch_id, user)
        if batch.status not in {"validated", "committed_with_errors"}:
            raise ConflictError("请先完成批次校验")
        rows = list(self.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id)))
        try:
            for row in rows:
                if row.status in {"imported", "imported_no_observation"}:
                    continue
                data = dict(row.normalized_data or self._normalize(row.raw_data, batch.mapping, f"{IMPORT_TREE_PREFIX}{batch.id[:8]}-{row.source_row_number}"))
                tree_code = str(data.get("tree_code") or "").strip()
                species_name = str(data.get("species_name") or "").strip()
                dead = self._is_dead_record(data)
                if not tree_code or not species_name:
                    # 单木号缺失时使用批次+源行生成可追踪编号；树种缺失则保持空值。
                    # 导入不再被“补录”状态阻断，问题只通过异常工作台提示。
                    if not tree_code:
                        tree_code = f"{IMPORT_TREE_PREFIX}{batch.id[:8]}-{row.source_row_number}"
                        data["tree_code"] = tree_code
                    if "species_name" not in data:
                        data["species_name"] = ""
                    species_name = str(data.get("species_name") or "").strip()
                survey_date = self.engine._date(data.get("survey_date"))
                dbh = self._decimal(data.get("diameter_at_breast_height"))
                tree_height = self._decimal(data.get("tree_height"))
                tree = self.db.scalar(
                    select(Tree).where(Tree.plot_id == batch.plot_id, Tree.tree_code == tree_code)
                )
                if not tree:
                    tree = Tree(
                        plot_id=batch.plot_id,
                        extra_data=data.get("extra_data") if isinstance(data.get("extra_data"), dict) else {},
                        record_number=str(data.get("record_number") or ""),
                        tree_code=tree_code,
                        species_name=species_name,
                        species_code=str(data.get("species_code") or ""),
                        tag_code=str(data.get("tag_code") or ""),
                        position_x=self._decimal(data.get("position_x")),
                        position_y=self._decimal(data.get("position_y")),
                        first_survey_date=survey_date,
                        current_status=str(data.get("tree_status") or ("死亡" if dead else "活立木")),
                    )
                    self.db.add(tree)
                    self.db.flush()
                else:
                    if tree.deleted_at is not None:
                        tree.deleted_at = None
                    if species_name:
                        tree.species_name = species_name
                    if isinstance(data.get("extra_data"), dict) and data.get("extra_data"):
                        tree.extra_data = {**(tree.extra_data or {}), **data["extra_data"]}
                    if data.get("record_number") not in (None, ""):
                        tree.record_number = str(data.get("record_number"))
                    if data.get("species_code") not in (None, ""):
                        tree.species_code = str(data.get("species_code"))
                    if data.get("tag_code") not in (None, ""):
                        tree.tag_code = str(data.get("tag_code"))
                    if "tree_status" in data:
                        tree.current_status = str(data.get("tree_status") or ("死亡" if dead else "活立木"))
                    elif dead:
                        tree.current_status = "死亡"
                    if data.get("position_x") not in (None, ""):
                        tree.position_x = self._decimal(data.get("position_x"))
                    if data.get("position_y") not in (None, ""):
                        tree.position_y = self._decimal(data.get("position_y"))
                    if survey_date and tree.first_survey_date is None:
                        tree.first_survey_date = survey_date
                self.db.query(ValidationIssue).filter(
                    ValidationIssue.import_batch_id == batch.id,
                    ValidationIssue.source_row_number == row.source_row_number,
                ).update({ValidationIssue.tree_id: tree.id}, synchronize_session=False)
                duplicate = self.db.scalar(
                    select(TreeObservation).where(
                        TreeObservation.tree_id == tree.id,
                        TreeObservation.survey_date == survey_date,
                    )
                ) if survey_date else None
                if duplicate:
                    # 同一“单木号 + 年份”不再新增重复行；重新导入时同步修正
                    # 旧版本把空值、死亡和蓄积量映射错的问题。
                    if duplicate.source_type in {"import", None}:
                        self._sync_existing_observation(duplicate, data, batch.source_file_id, row.source_row_number)
                    row.imported_record_id = duplicate.id
                    row.status = "already_exists"
                    continue
                if dead and (survey_date is None or dbh is None or tree_height is None):
                    row.imported_record_id = tree.id
                    row.status = "imported_no_observation"
                    continue
                if survey_date is None:
                    pending = {
                        field: data.get(field)
                        for field in (
                            "diameter_at_breast_height",
                            "tree_height",
                            "crown_base_height",
                            "crown_width_east_west",
                            "crown_width_north_south",
                            "crown_width",
                            "stand_volume",
                        )
                        if data.get(field) not in (None, "")
                    }
                    if pending:
                        # 没有调查日期时无法建立正式观测行（日期是历史记录的唯一键），
                        # 但仍把原始测量值放在单木台账的扩展字段中，绝不改成“待补录”占位值。
                        tree.extra_data = {
                            **(tree.extra_data or {}),
                            **pending,
                        }
                    row.imported_record_id = tree.id
                    row.status = "imported_no_observation"
                    continue
                observation = TreeObservation(
                    tree_id=tree.id,
                    survey_date=survey_date,
                    diameter_at_breast_height=dbh,
                    tree_height=tree_height,
                    crown_width_east_west=self._decimal(data.get("crown_width_east_west")),
                    crown_width_north_south=self._decimal(data.get("crown_width_north_south")),
                    crown_width=self._decimal(data.get("crown_width")),
                    crown_base_height=self._decimal(data.get("crown_base_height")),
                    stand_volume=self._decimal(data.get("stand_volume")),
                    harvest_status=str(data.get("harvest_status") or ""),
                    disaster_type=str(data.get("disaster_type") or ""),
                    disaster_degree=str(data.get("disaster_degree") or ""),
                    disaster_part=str(data.get("disaster_part") or ""),
                    health_status=str(data.get("health_status") or "健康"),
                    tree_status=str(data.get("tree_status") or ("死亡" if dead else "活立木")),
                    surveyor_id=user.id,
                    source_type="import",
                    source_file_id=batch.source_file_id,
                    source_row_number=row.source_row_number,
                    review_status="pending_confirmation" if row.status == "warning" else "draft",
                    notes=str(data.get("notes") or ""),
                    extra_data=data.get("extra_data") if isinstance(data.get("extra_data"), dict) else {},
                )
                self.db.add(observation)
                self.db.flush()
                row.imported_record_id = observation.id
                row.status = "imported"
            # 校验异常不再阻断导入；异常行也已写入正式台账，问题在异常工作台继续跟踪。
            batch.status = "committed"
            batch.completed_at = datetime.now(UTC)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return batch

    @staticmethod
    def _sync_existing_observation(
        observation: TreeObservation,
        data: dict[str, Any],
        source_file_id: str | None,
        source_row_number: int | None,
    ) -> None:
        numeric_fields = (
            "diameter_at_breast_height",
            "tree_height",
            "crown_width_east_west",
            "crown_width_north_south",
            "crown_width",
            "crown_base_height",
            "stand_volume",
        )
        text_fields = (
            "harvest_status",
            "disaster_type",
            "disaster_degree",
            "disaster_part",
            "health_status",
            "tree_status",
            "notes",
        )
        for field in numeric_fields:
            if field in data:
                setattr(observation, field, ImportService._decimal(data.get(field)))
        for field in text_fields:
            if field in data:
                setattr(observation, field, str(data.get(field) or ""))
        if isinstance(data.get("extra_data"), dict):
            observation.extra_data = data["extra_data"]
        if source_file_id:
            observation.source_file_id = source_file_id
        if source_row_number is not None:
            observation.source_row_number = source_row_number

    def batch_update(
        self,
        batch_id: str,
        row_ids: list[str],
        field_name: str,
        operation: str,
        value: Any,
        reason: str,
        user: User,
    ) -> int:
        batch = self._batch(batch_id, user)
        query = select(ImportRow).where(ImportRow.batch_id == batch.id)
        if row_ids:
            query = query.where(ImportRow.id.in_(row_ids))
        rows = list(self.db.scalars(query))
        for row in rows:
            data = dict(row.normalized_data or self._normalize(row.raw_data, batch.mapping, f"{IMPORT_TREE_PREFIX}{batch.id[:8]}-{row.source_row_number}"))
            old = data.get(field_name)
            if operation == "set":
                new = value
            elif operation == "divide":
                new = str(Decimal(str(old)) / Decimal(str(value)))
            elif operation == "multiply":
                new = str(Decimal(str(old)) * Decimal(str(value)))
            else:
                issue = self.db.scalar(
                    select(ValidationIssue).where(
                        ValidationIssue.import_batch_id == batch.id,
                        ValidationIssue.field_name == field_name,
                        ValidationIssue.current_value == str(old),
                        ValidationIssue.suggested_value.is_not(None),
                    )
                )
                if not issue:
                    continue
                new = issue.suggested_value
            data[field_name] = json_value(new)
            row.normalized_data = data
            row.status = "modified"
            self.db.add(
                DataChangeLog(
                    table_name="import_rows",
                    record_id=row.id,
                    field_name=field_name,
                    old_value=str(old),
                    new_value=str(new),
                    change_reason=reason,
                    changed_by=user.id,
                )
            )
        batch.status = "preview"
        self.db.commit()
        return len(rows)

    def preview(self, batch_id: str, user: User, page: int | None = None, per_page: int | None = None) -> list[ImportRow] | dict[str, Any]:
        batch = self._batch(batch_id, user)
        query = select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.source_row_number)
        if page is None or per_page is None:
            return list(self.db.scalars(query))
        total = int(self.db.scalar(select(func.count(ImportRow.id)).where(ImportRow.batch_id == batch.id)) or 0)
        items = list(self.db.scalars(query.offset((page - 1) * per_page).limit(per_page)))
        return {"items": items, "total": total, "page": page, "per_page": per_page}

    def issues(
        self,
        batch_id: str,
        user: User,
        severity: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> list[ValidationIssue] | dict[str, Any]:
        batch = self._batch(batch_id, user)
        filters = [ValidationIssue.import_batch_id == batch.id]
        if severity:
            filters.append(ValidationIssue.severity == severity)
        query = select(ValidationIssue).where(*filters)
        ordered = query.order_by(ValidationIssue.created_at.desc())
        if page is None or per_page is None:
            return list(self.db.scalars(ordered))
        total = int(self.db.scalar(select(func.count(ValidationIssue.id)).where(*filters)) or 0)
        items = list(self.db.scalars(ordered.offset((page - 1) * per_page).limit(per_page)))
        return {"items": items, "total": total, "page": page, "per_page": per_page}

    @staticmethod
    def auto_mapping(headers: list[str]) -> dict[str, str]:
        mapping: dict[str, str] = {}
        aliases = {
            ImportService._header_key(alias): field
            for field, names in FIELD_ALIASES.items()
            for alias in names
        }
        for header in headers:
            normalized = ImportService._header_key(header)
            if normalized in aliases:
                mapping[str(header)] = aliases[normalized]
                continue
            for alias, field in aliases.items():
                if len(alias) >= 2 and alias in normalized:
                    mapping[str(header)] = field
                    break
        ordered: dict[str, str] = {}
        for field in IMPORT_FIELD_ORDER:
            for source, target in mapping.items():
                if target == field and source not in ordered:
                    ordered[source] = target
        for source, target in mapping.items():
            if source not in ordered:
                ordered[source] = target
        return ordered

    @staticmethod
    def _header_key(value: Any) -> str:
        return re.sub(r"[\s_\-()（）\[\]【】]", "", str(value).strip().casefold())

    @staticmethod
    def _parse(content: bytes, suffix: str) -> list[dict[str, Any]]:
        rows = SpreadsheetParser().parse(content, suffix)
        return ImportService._expand_yearly_rows(rows)

    @classmethod
    def _expand_yearly_rows(cls, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """将“胸径_2015 / 树高_2015”这类横向年份字段展开成独立观测行。"""
        base_keys = {
            (str(row.get("tree_code") or "").strip().casefold(), cls._year_from_value(row.get("survey_date")))
            for row in rows
            if row.get("tree_code") not in (None, "") and cls._year_from_value(row.get("survey_date"))
        }
        result = list(rows)
        generated_keys: set[tuple[str, int]] = set()
        for row in rows:
            tree_code = str(row.get("tree_code") or "").strip()
            if not tree_code or not isinstance(row.get("extra_data"), dict):
                continue
            extras = row["extra_data"]
            years = sorted(
                {
                    int(match.group(1))
                    for key in extras
                    for match in [re.search(r"(20\d{2})", str(key))]
                    if match and cls._is_yearly_metric_key(str(key))
                }
            )
            for year in years:
                key = (tree_code.casefold(), year)
                if key in base_keys or key in generated_keys:
                    continue
                derived = dict(row)
                derived["__generated_year__"] = year
                derived["survey_date"] = f"{year}-01-01"
                derived["tree_status"] = ""
                derived["health_status"] = ""
                derived["harvest_status"] = ""
                derived["disaster_type"] = ""
                derived["disaster_degree"] = ""
                derived["disaster_part"] = ""
                derived["notes"] = ""
                for target, markers in {
                    "diameter_at_breast_height": ("胸径",),
                    "tree_height": ("树高",),
                    "crown_base_height": ("枝下高", "活枝下高"),
                    "crown_width": ("冠幅",),
                    "stand_volume": ("蓄积",),
                }.items():
                    derived[target] = cls._yearly_value(extras, year, markers)
                result.append(derived)
                generated_keys.add(key)
        return result

    @staticmethod
    def _year_from_value(value: Any) -> int | None:
        match = re.match(r"(20\d{2})", str(value or "").strip())
        return int(match.group(1)) if match else None

    @staticmethod
    def _yearly_value(extras: dict[str, Any], year: int, markers: tuple[str, ...]) -> Any:
        for key, value in extras.items():
            text = str(key)
            if str(year) in text and any(marker in text for marker in markers):
                return value
        return None

    def _normalize(self, raw: dict[str, Any], mapping: dict[str, str], fallback_tree_code: str | None = None) -> dict[str, Any]:
        normalized: dict[str, Any] = {}
        extras = dict(raw.get("extra_data")) if isinstance(raw.get("extra_data"), dict) else {}
        date_precision = str(extras.get(SURVEY_DATE_PRECISION_KEY) or "").strip() or None
        numeric = {
            "diameter_at_breast_height",
            "tree_height",
            "crown_width",
            "crown_width_east_west",
            "crown_width_north_south",
            "crown_base_height",
            "stand_volume",
            "position_x",
            "position_y",
        }
        for source, target in mapping.items():
            value = raw.get(source)
            if isinstance(value, str):
                value = value.strip()
            if target == "survey_date" and date_precision is None:
                date_precision = self._date_precision(value)
            if self._is_dead_marker(value):
                value = "死亡" if target in {"tree_status", "health_status", "harvest_status"} else None
            elif self._is_blank_marker(value):
                value = None
            if target == "tree_status" and isinstance(value, str):
                status_key = value.strip().casefold()
                if status_key in {"是", "yes", "y", "死亡", "dead"}:
                    value = "死亡"
                elif status_key in {"否", "no", "n"}:
                    value = "活立木"
            if target in numeric and value not in (None, ""):
                parsed = self._coerce_numeric(value, target)
                if parsed is None:
                    extras[f"原始_{source}"] = json_value(value)
                    value = None
                else:
                    value = str(parsed)
            if target == "survey_date" and isinstance(value, datetime):
                value = value.date().isoformat()
            elif target == "survey_date" and isinstance(value, date):
                value = value.isoformat()
            elif target == "survey_date" and isinstance(value, int | float | Decimal):
                numeric_year = int(value)
                if value == numeric_year and 1900 <= numeric_year <= 2200:
                    value = f"{numeric_year}-01-01"
            elif target == "survey_date" and isinstance(value, str):
                date_text = value.strip()
                year_only = re.fullmatch(r"(20\d{2})年?", date_text)
                year_month = re.fullmatch(r"(20\d{2})年?(\d{1,2})月?", date_text)
                year_month_day = re.fullmatch(r"(20\d{2})年?(\d{1,2})月?(\d{1,2})日?", date_text)
                if year_only:
                    value = f"{year_only.group(1)}-01-01"
                elif year_month:
                    value = f"{year_month.group(1)}-{int(year_month.group(2)):02d}-01"
                elif year_month_day:
                    value = f"{year_month_day.group(1)}-{int(year_month_day.group(2)):02d}-{int(year_month_day.group(3)):02d}"
                else:
                    normalized_date = date_text.replace("/", "-").replace(".", "-")
                    if re.fullmatch(r"20\d{2}-\d{1,2}", normalized_date):
                        year, month = normalized_date.split("-")
                        value = f"{year}-{int(month):02d}-01"
            normalized[target] = json_value(value)
        east_west = self._coerce_numeric(normalized.get("crown_width_east_west"), "crown_width_east_west")
        north_south = self._coerce_numeric(normalized.get("crown_width_north_south"), "crown_width_north_south")
        if normalized.get("crown_width") in (None, ""):
            normalized["crown_width"] = json_value(
                (east_west + north_south) / Decimal("2")
                if east_west is not None and north_south is not None
                else None
            )
        extras.update({
            str(source): json_value(value)
            for source, value in raw.items()
            if source not in {"extra_data", "__generated_year__"}
            and source not in mapping
            and not self._is_missing_marker(value)
            and not self._is_yearly_metric_key(str(source))
        })
        extras = {
            key: value for key, value in extras.items() if not self._is_yearly_metric_key(str(key))
        }
        if extras:
            normalized["extra_data"] = extras
        if date_precision:
            normalized["survey_date_precision"] = date_precision
        if normalized.get("tree_code") in (None, "") and fallback_tree_code:
            normalized["tree_code"] = fallback_tree_code
        if normalized.get("species_name") in (None, ""):
            # 树种缺失时保留空字符串；不能写入“待补录树种”这类伪造值。
            normalized["species_name"] = ""
        return normalized

    @staticmethod
    def _date_precision(value: Any) -> str | None:
        if isinstance(value, datetime | date):
            return "day"
        if isinstance(value, int | float | Decimal):
            numeric = int(value)
            return "year" if value == numeric and 1900 <= numeric <= 2200 else "day"
        if not isinstance(value, str):
            return None
        text = value.strip()
        if re.fullmatch(r"20\d{2}年?", text):
            return "year"
        if re.fullmatch(r"20\d{2}年?\d{1,2}月?", text) or re.fullmatch(r"20\d{2}-\d{1,2}", text):
            return "month"
        if re.fullmatch(r"20\d{2}[年/-]\d{1,2}[月/-]\d{1,2}日?", text):
            return "day"
        return None

    @staticmethod
    def _coerce_numeric(value: Any, target: str) -> Decimal | None:
        if value in (None, ""):
            return None
        if isinstance(value, Decimal | int | float):
            try:
                return Decimal(str(value))
            except InvalidOperation:
                return None
        unit_text = str(value).strip().lower().replace("，", ",")
        has_mm = "mm" in unit_text or "毫米" in unit_text
        has_cm = "cm" in unit_text or "厘米" in unit_text
        cleaned = (
            unit_text.replace(",", "")
            .replace("厘米", "")
            .replace("毫米", "")
            .replace("cm", "")
            .replace("mm", "")
            .replace("米", "")
            .replace("m", "")
            .replace(" ", "")
        )
        if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned):
            return None
        try:
            decimal = Decimal(cleaned)
        except InvalidOperation:
            return None
        if target == "diameter_at_breast_height" and has_mm:
            decimal /= Decimal("10")
        elif target != "diameter_at_breast_height" and has_cm:
            decimal /= Decimal("100")
        return decimal

    @staticmethod
    def _is_yearly_metric_key(value: str) -> bool:
        return bool(re.search(r"20\d{2}", value)) and any(
            marker in value for marker in ("胸径", "树高", "枝下高", "活枝下高", "冠幅", "蓄积")
        )

    @classmethod
    def _is_missing_marker(cls, value: Any) -> bool:
        return isinstance(value, str) and value.strip().casefold() in DEAD_MARKERS | {"", "—", "-", "无"}

    @staticmethod
    def _is_blank_marker(value: Any) -> bool:
        return isinstance(value, str) and value.strip().casefold() in {"", "—", "-", "无"}

    @classmethod
    def _is_dead_record(cls, data: dict[str, Any]) -> bool:
        status_values = (
            data.get("tree_status"),
            data.get("health_status"),
            data.get("harvest_status"),
            data.get("notes"),
        )
        if any(cls._is_dead_marker(value) for value in status_values):
            return True
        return not data.get("diameter_at_breast_height") and not data.get("tree_height") and any(
            cls._is_missing_marker(value) for value in data.values()
        )

    @staticmethod
    def _is_dead_marker(value: Any) -> bool:
        return isinstance(value, str) and value.strip().casefold() in DEAD_MARKERS

    def _batch(self, batch_id: str, user: User) -> ImportBatch:
        batch = self.repo.batch(batch_id, user)
        if not batch:
            raise NotFoundError("导入批次")
        return batch

    def _upsert_mapping(self, project_id: str, mapping: dict[str, str]) -> None:
        template = self.db.scalar(select(MappingTemplate).where(MappingTemplate.project_id == project_id))
        if template:
            template.mapping = mapping
        else:
            self.db.add(MappingTemplate(project_id=project_id, mapping=mapping))

    @staticmethod
    def _decimal(value: Any) -> Decimal | None:
        if value in (None, ""):
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            return None
