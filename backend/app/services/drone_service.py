"""无人机外业航次记录管理。"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BusinessValidationError, NotFoundError
from app.models.models import DroneFlight, GeoFile, Plot, Project, User
from app.repositories.domain import DomainRepository

SENSOR_TYPES = {"可见光", "多光谱", "热成像", "烟感", "激光雷达", "高光谱"}

# 《无人机数据集统计》工作簿的列名关键词 → 航次字段
COLUMN_ALIASES = {
    "flight_date": ("飞行日期", "日期"),
    "location": ("样地位置", "位置"),
    "terra_project": ("TERRA项目", "项目名称"),
    "route_name": ("航线名称", "航次名称"),
    "area_sqm": ("测区面积", "面积"),
    "plot_category": ("样地类别",),
    "weather": ("天气",),
    "plot_name": ("样地名称",),
    "tilt_gsd": ("三维倾斜分辨率",),
    "ortho_gsd": ("正射分辨率", "分辨率"),
    "altitude": ("飞行高度", "航高"),
    "duration": ("飞行时间", "时长"),
    "forward_overlap": ("航向重叠",),
    "side_overlap": ("旁向重叠",),
    "multispectral": ("多光谱",),
    "pilot": ("飞行人员", "飞手"),
    "backup": ("硬盘备份", "备份位置", "数据位置"),
    "remarks": ("备注",),
}
EXCEL_EPOCH = date(1899, 12, 30)


def parse_number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, int | float):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group()) if match else None


def parse_flight_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, int | float) and 30000 < value < 60000:
        return EXCEL_EPOCH + timedelta(days=int(value))
    text = str(value).strip()
    match = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
    if match:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    serial = parse_number(text)
    if serial and 30000 < serial < 60000:
        return EXCEL_EPOCH + timedelta(days=int(serial))
    return None


class DroneFlightService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)

    def list(self, user: User, project_id: str | None = None) -> list[DroneFlight]:
        project_ids = self.repo.accessible_projects_query(user).with_only_columns(Project.id)
        query = select(DroneFlight).where(DroneFlight.project_id.in_(project_ids))
        if project_id:
            query = query.where(DroneFlight.project_id == project_id)
        return list(self.db.scalars(query.order_by(DroneFlight.flight_date.desc().nullslast(), DroneFlight.created_at.desc()).limit(200)))

    def get(self, flight_id: str, user: User) -> DroneFlight:
        flight = self.db.get(DroneFlight, flight_id)
        if not flight or not self.repo.project(flight.project_id, user):
            raise NotFoundError("无人机航次")
        return flight

    def create(self, payload: dict[str, Any], user: User) -> DroneFlight:
        data = self._validated(payload)
        project = self.repo.project(data["project_id"], user)
        if not project:
            raise NotFoundError("项目")
        flight = DroneFlight(created_by=user.id, **data)
        self.db.add(flight)
        self.db.commit()
        self.db.refresh(flight)
        return flight

    def update(self, flight_id: str, payload: dict[str, Any], user: User) -> DroneFlight:
        flight = self.get(flight_id, user)
        data = self._validated(payload, existing=flight)
        for field, value in data.items():
            setattr(flight, field, value)
        self.db.commit()
        self.db.refresh(flight)
        return flight

    def delete(self, flight_id: str, user: User) -> None:
        flight = self.get(flight_id, user)
        self.db.delete(flight)
        self.db.commit()

    async def import_excel(self, project_id: str, upload: UploadFile, user: User) -> dict[str, Any]:
        """导入《无人机数据集统计》式工作簿：每个工作表一年，按列名关键词自动映射。"""
        from io import BytesIO

        from openpyxl import load_workbook

        project = self.repo.project(project_id, user)
        if not project:
            raise NotFoundError("项目")
        content = await upload.read()
        if not content:
            raise BusinessValidationError("上传文件不能为空")
        try:
            workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001 - openpyxl 对损坏文件抛出的类型不固定
            raise BusinessValidationError(f"无法读取该 Excel 文件，请确认未损坏（{type(exc).__name__}）") from exc

        created, skipped = 0, 0
        skipped_reasons: list[str] = []
        seen: set[tuple[str, str]] = set()
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            if not header:
                continue
            header = [str(cell).strip() if cell is not None else "" for cell in header]
            column_map: dict[str, int] = {}
            for field, aliases in COLUMN_ALIASES.items():
                for index, text in enumerate(header):
                    if any(alias in text for alias in aliases) and index not in column_map.values():
                        column_map[field] = index
                        break
            sheet_year_match = re.search(r"(20\d{2})", sheet_name)
            sheet_year = int(sheet_year_match.group(1)) if sheet_year_match else None
            for row in rows:
                def cell(key: str, _row: tuple = row, _map: dict = column_map) -> Any:
                    index = _map.get(key)
                    return _row[index] if index is not None and index < len(_row) else None

                route_name = str(cell("route_name") or "").strip()
                if not route_name:
                    continue
                flight_date = parse_flight_date(cell("flight_date"))
                if flight_date is None and sheet_year:
                    flight_date = date(sheet_year, 1, 1)
                flight_code = f"{route_name}-{flight_date:%Y%m%d}" if flight_date else route_name
                key = (flight_code, str(cell("terra_project") or ""))
                if key in seen:
                    skipped += 1
                    skipped_reasons.append(f"{flight_code}：与本次导入中的记录重复")
                    continue
                seen.add(key)
                if self.db.scalar(select(DroneFlight).where(DroneFlight.flight_code == flight_code, DroneFlight.project_id == project_id)):
                    skipped += 1
                    skipped_reasons.append(f"{flight_code}：项目中已存在同编码航次")
                    continue
                multispectral = str(cell("multispectral") or "").strip()
                sensor = "多光谱" if multispectral in ("是", "有", "true", "True") else "可见光"
                area_sqm = parse_number(cell("area_sqm"))
                parts = [str(cell(k) or "").strip() for k in ("location", "plot_category", "plot_name", "terra_project", "backup")]
                remark_source = str(cell("remarks") or "").strip()
                remarks = "；".join([p for p in parts if p] + ([remark_source] if remark_source else []))[:2000]
                flight = DroneFlight(
                    project_id=project_id,
                    flight_code=flight_code[:80],
                    flight_date=flight_date,
                    sensor_type=sensor,
                    pilot=str(cell("pilot") or "").strip()[:80],
                    weather=str(cell("weather") or "").strip()[:160],
                    duration_minutes=int(parse_number(cell("duration"))) if parse_number(cell("duration")) is not None else None,
                    altitude_m=parse_number(cell("altitude")),
                    gsd_cm=parse_number(cell("ortho_gsd")) or parse_number(cell("tilt_gsd")),
                    forward_overlap_pct=parse_number(cell("forward_overlap")),
                    side_overlap_pct=parse_number(cell("side_overlap")),
                    area_ha=area_sqm / 10000 if area_sqm else None,
                    route_summary="航线数据来自《无人机数据集统计》批量导入",
                    remarks=remarks,
                    created_by=user.id,
                )
                self.db.add(flight)
                created += 1
        self.db.commit()
        return {"created": created, "skipped": skipped, "skipped_reasons": skipped_reasons[:20]}

    def _validated(self, payload: dict[str, Any], existing: DroneFlight | None = None) -> dict[str, Any]:
        project_id = payload.get("project_id") or (existing.project_id if existing else None)
        if not project_id:
            raise BusinessValidationError("请选择所属项目")
        flight_code = str(payload.get("flight_code") or (existing.flight_code if existing else "")).strip()
        if not flight_code:
            raise BusinessValidationError("请填写航次编码，例如 LM001-2026-0901-01")
        sensor_type = str(payload.get("sensor_type") or (existing.sensor_type if existing else "可见光")).strip()
        if sensor_type not in SENSOR_TYPES:
            raise BusinessValidationError(f"传感器类型仅支持：{'、'.join(sorted(SENSOR_TYPES))}")
        geo_file_id = payload.get("geo_file_id") or None
        if geo_file_id:
            geo_file = self.db.get(GeoFile, geo_file_id)
            if not geo_file:
                raise NotFoundError("关联影像")
        plot_id = payload.get("plot_id") or None
        if plot_id:
            plot = self.db.get(Plot, plot_id)
            if not plot or plot.project_id != project_id:
                raise BusinessValidationError("所选样地不属于该项目")
        data: dict[str, Any] = {"project_id": project_id, "flight_code": flight_code, "sensor_type": sensor_type, "geo_file_id": geo_file_id, "plot_id": plot_id}
        for field in ("flight_date", "drone_model", "pilot", "weather", "takeoff_time", "landing_time", "route_summary", "remarks"):
            if field in payload or existing is None:
                data[field] = payload.get(field)
        for field in (
            "duration_minutes",
            "image_count",
            "route_point_count",
        ):
            if field in payload or existing is None:
                value = payload.get(field)
                data[field] = int(value) if value not in (None, "") else None
        for field in (
            "altitude_m",
            "speed_ms",
            "gsd_cm",
            "forward_overlap_pct",
            "side_overlap_pct",
            "area_ha",
            "takeoff_longitude",
            "takeoff_latitude",
            "landing_longitude",
            "landing_latitude",
        ):
            if field in payload or existing is None:
                value = payload.get(field)
                data[field] = float(value) if value not in (None, "") else None
        for lon_field in ("takeoff_longitude", "landing_longitude"):
            value = data.get(lon_field)
            if value is not None and not -180 <= value <= 180:
                raise BusinessValidationError("经度必须在 -180 到 180 之间")
        for lat_field in ("takeoff_latitude", "landing_latitude"):
            value = data.get(lat_field)
            if value is not None and not -90 <= value <= 90:
                raise BusinessValidationError("纬度必须在 -90 到 90 之间")
        return data
