"""遥感影像与矢量图文件管理：GeoTIFF 上传、shapefile 打包上传、安全存储与下载。

大尺寸 GeoTIFF（GB 级）采用流式写入，并在保存后由服务端按稀疏行采样
生成预览 JPEG（含地理配准信息），前端以影像叠加方式渲染，避免整体读入内存。
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BusinessValidationError, NotFoundError
from app.geo_engine.tiff import build_preview
from app.models.models import GeoFile, Project, User
from app.repositories.domain import DomainRepository

ALLOWED_SUFFIXES = {".tif": "raster", ".tiff": "raster", ".zip": "vector"}
CONTENT_TYPES = {".tif": "image/tiff", ".tiff": "image/tiff", ".zip": "application/zip"}


def has_valid_signature(head: bytes, suffix: str) -> bool:
    if suffix in {".tif", ".tiff"}:
        return head.startswith(b"II*\x00") or head.startswith(b"MM\x00*")
    if suffix == ".zip":
        return head.startswith(b"PK\x03\x04") and len(head) > 200
    return False


def guess_kind(filename: str) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    kind = ALLOWED_SUFFIXES.get(suffix)
    if not kind:
        raise BusinessValidationError("仅支持 .tif/.tiff 栅格影像和打包 .shp/.shx/.dbf/.prj 的 .zip 矢量压缩包")
    return suffix, kind


def _geo_dir() -> Path:
    directory = (get_settings().upload_dir / "geo").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


class GeoService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)

    async def create(
        self, project_id: str, upload: UploadFile, user: User, note: str = "", plot_id: str | None = None
    ) -> GeoFile:
        project = self.repo.project(project_id, user)
        if not project:
            raise NotFoundError("项目")
        plot = None
        if plot_id:
            plot = self.repo.plot(plot_id, user)
            if not plot or plot.project_id != project.id:
                raise NotFoundError("样地")
        original_name = Path(upload.filename or "").name
        if not original_name:
            raise BusinessValidationError("请选择要上传的文件")
        suffix, kind = guess_kind(original_name)
        settings = get_settings()
        max_bytes = settings.geo_max_upload_mb * 1024 * 1024

        geo_dir = _geo_dir()
        stored_name = f"{uuid4().hex}{suffix}"
        stored_path = geo_dir / stored_name
        if geo_dir not in stored_path.parents:
            raise BusinessValidationError("文件存储路径无效")

        # 流式写入：GB 级影像不再整体读入内存
        total = 0
        head = b""
        try:
            with stored_path.open("wb") as out:
                while True:
                    chunk = await upload.read(8 * 1024 * 1024)
                    if not chunk:
                        break
                    if not head:
                        head = chunk[:256]
                    total += len(chunk)
                    if total > max_bytes:
                        raise BusinessValidationError(f"文件不能超过 {settings.geo_max_upload_mb} MB，请先在无人机软件中切片或压缩")
                    out.write(chunk)
        except BusinessValidationError:
            stored_path.unlink(missing_ok=True)
            raise
        if total == 0:
            stored_path.unlink(missing_ok=True)
            raise BusinessValidationError("上传文件不能为空")
        if not has_valid_signature(head, suffix):
            stored_path.unlink(missing_ok=True)
            if kind == "vector":
                raise BusinessValidationError("zip 压缩包无效或为空包；请把 .shp/.shx/.dbf/.prj 一起打包后上传")
            raise BusinessValidationError("文件内容与扩展名不一致，可能不是有效的 GeoTIFF 影像")

        preview_ready = False
        preview_bounds = None
        preview_epsg = None
        image_width = None
        image_height = None
        if kind == "raster" and total > settings.geo_preview_threshold_mb * 1024 * 1024:
            preview = build_preview(stored_path, geo_dir / f"{stored_name}.preview.png")
            if preview:
                preview_ready = True
                preview_bounds = preview["bounds"]
                preview_epsg = preview["epsg"]
                image_width = preview["width"]
                image_height = preview["height"]

        geo_file = GeoFile(
            project_id=project_id,
            plot_id=plot.id if plot else None,
            original_filename=original_name,
            stored_filename=stored_name,
            kind=kind,
            file_size=total,
            note=note.strip()[:255],
            uploaded_by=user.id,
            preview_ready=preview_ready,
            preview_bounds=preview_bounds,
            preview_epsg=preview_epsg,
            image_width=image_width,
            image_height=image_height,
        )
        self.db.add(geo_file)
        self.db.commit()
        self.db.refresh(geo_file)
        return geo_file

    def list(self, user: User, project_id: str | None = None) -> list[GeoFile]:
        project_ids = self.repo.accessible_projects_query(user).with_only_columns(Project.id)
        query = select(GeoFile).where(GeoFile.project_id.in_(project_ids))
        if project_id:
            query = query.where(GeoFile.project_id == project_id)
        return list(self.db.scalars(query.order_by(GeoFile.created_at.desc()).limit(200)))

    def get(self, geo_file_id: str, user: User) -> GeoFile:
        geo_file = self.db.get(GeoFile, geo_file_id)
        if not geo_file or not self.repo.project(geo_file.project_id, user):
            raise NotFoundError("影像文件")
        return geo_file

    def open_path(self, geo_file_id: str, user: User) -> tuple[GeoFile, Path, str]:
        geo_file = self.get(geo_file_id, user)
        geo_dir = _geo_dir()
        path = geo_dir / geo_file.stored_filename
        if geo_dir not in path.parents or not path.is_file():
            raise NotFoundError("影像文件")
        suffix = Path(geo_file.original_filename).suffix.lower()
        return geo_file, path, CONTENT_TYPES.get(suffix, "application/octet-stream")

    def open_preview(self, geo_file_id: str, user: User) -> Path:
        geo_file = self.get(geo_file_id, user)
        if not geo_file.preview_ready:
            raise NotFoundError("影像预览")
        path = _geo_dir() / f"{geo_file.stored_filename}.preview.png"
        if not path.is_file():
            raise NotFoundError("影像预览")
        return path

    def delete(self, geo_file_id: str, user: User) -> None:
        geo_file = self.get(geo_file_id, user)
        geo_dir = _geo_dir()
        for name in (geo_file.stored_filename, f"{geo_file.stored_filename}.preview.png"):
            path = geo_dir / name
            if geo_dir in path.parents and path.is_file():
                path.unlink()
        self.db.delete(geo_file)
        self.db.commit()
