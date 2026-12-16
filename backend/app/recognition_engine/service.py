import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BusinessValidationError, ConflictError, NotFoundError
from app.import_engine.service import ImportService
from app.models.models import ImportBatch, Project, RecognitionTask, SourceFile, User
from app.recognition_engine.parsers import PdfTextTableParser
from app.recognition_engine.providers import HttpOcrProvider
from app.repositories.domain import DomainRepository

ALLOWED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def has_valid_signature(content: bytes, suffix: str) -> bool:
    if suffix == ".pdf":
        return content.startswith(b"%PDF-")
    if suffix == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if suffix == ".webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


class RecognitionService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)

    async def create(self, project_id: str, plot_id: str, upload: UploadFile, user: User) -> RecognitionTask:
        project = self.repo.project(project_id, user)
        plot = self.repo.plot(plot_id, user)
        if not project or not plot or plot.project_id != project.id:
            raise NotFoundError("项目或样地")
        original_name = Path(upload.filename or "").name
        suffix = Path(original_name).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise BusinessValidationError("仅支持 PDF、PNG、JPG、JPEG 和 WebP 文件")
        content = await upload.read()
        settings = get_settings()
        if not content:
            raise BusinessValidationError("上传文件不能为空")
        if len(content) > settings.recognition_max_upload_mb * 1024 * 1024:
            raise BusinessValidationError(f"识别文件不能超过 {settings.recognition_max_upload_mb} MB")
        if not has_valid_signature(content, suffix):
            raise BusinessValidationError("文件内容与扩展名不一致或文件已损坏")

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
            parse_status="recognition_queued",
            parse_result_summary={},
        )
        self.db.add(source)
        self.db.flush()
        task = RecognitionTask(
            project_id=project_id,
            plot_id=plot_id,
            source_file_id=source.id,
            created_by=user.id,
        )
        self.db.add(task)
        self.db.commit()
        return self._process(task, content, original_name, suffix)

    def list(self, user: User, project_id: str | None = None, status: str | None = None) -> list[RecognitionTask]:
        project_ids = self.repo.accessible_projects_query(user).with_only_columns(Project.id)
        query = select(RecognitionTask).where(RecognitionTask.project_id.in_(project_ids))
        if project_id:
            query = query.where(RecognitionTask.project_id == project_id)
        if status:
            query = query.where(RecognitionTask.status == status)
        return list(self.db.scalars(query.order_by(RecognitionTask.created_at.desc()).limit(100)))

    def get(self, task_id: str, user: User) -> RecognitionTask:
        task = self.db.get(RecognitionTask, task_id)
        if not task or not self.repo.project(task.project_id, user):
            raise NotFoundError("识别任务")
        return task

    def retry(self, task_id: str, user: User) -> RecognitionTask:
        task = self.get(task_id, user)
        if task.status == "converted":
            raise ConflictError("识别结果已转换为导入批次")
        source = self.db.get(SourceFile, task.source_file_id)
        if not source:
            raise NotFoundError("源文件")
        path = get_settings().upload_dir.resolve() / source.stored_filename
        if not path.is_file() or get_settings().upload_dir.resolve() not in path.parents:
            raise NotFoundError("源文件")
        return self._process(task, path.read_bytes(), source.original_filename, f".{source.file_type}")

    def to_import(self, task_id: str, user: User) -> ImportBatch:
        task = self.get(task_id, user)
        if task.import_batch_id:
            batch = self.db.get(ImportBatch, task.import_batch_id)
            if batch:
                return batch
        if task.status != "ready":
            raise ConflictError("只有识别完成的任务才能转入导入工作台")
        batch = ImportService(self.db).create_from_rows(
            task.project_id, task.plot_id, task.source_file_id, task.extracted_rows, user
        )
        task.import_batch_id = batch.id
        task.status = "converted"
        self.db.commit()
        self.db.refresh(task)
        return batch

    def _process(
        self, task: RecognitionTask, content: bytes, original_name: str, suffix: str
    ) -> RecognitionTask:
        settings = get_settings()
        source = self.db.get(SourceFile, task.source_file_id)
        task.status = "processing"
        task.progress = 20
        task.started_at = datetime.now(UTC)
        task.completed_at = None
        task.error_message = ""
        task.extracted_rows = []
        try:
            if suffix == ".pdf":
                try:
                    parsed = PdfTextTableParser().parse(content)
                except Exception:
                    parsed = None
                if parsed and parsed.rows:
                    task.parser_type = "pdf_text"
                    task.provider = "local"
                    task.extracted_rows = parsed.rows
                    task.raw_result = {
                        "method": "pdf_text",
                        "page_count": parsed.page_count,
                        "text_length": parsed.text_length,
                    }
                    task.confidence = None
                    task.status = "ready"
            if task.status != "ready" and settings.ocr_service_url:
                result = HttpOcrProvider(
                    settings.ocr_service_url,
                    settings.ocr_service_api_key,
                    settings.ocr_service_timeout_seconds,
                ).recognize(original_name, content, CONTENT_TYPES[suffix])
                if not result.rows:
                    raise BusinessValidationError("OCR 服务未识别出可用的数据行")
                task.parser_type = "external_ocr"
                task.provider = "http_ocr"
                task.extracted_rows = result.rows
                task.raw_result = result.raw_result
                task.confidence = Decimal(str(result.confidence)) if result.confidence is not None else None
                task.status = "ready"
            if task.status != "ready":
                task.parser_type = "external_ocr"
                task.provider = "unconfigured"
                task.status = "provider_required"
                task.error_message = "该文件需要 OCR 服务，请配置 FORESTRY_OCR_SERVICE_URL 后重试"
            if task.status == "ready":
                task.progress = 100
                task.completed_at = datetime.now(UTC)
                if source:
                    source.parse_status = "recognized"
                    source.parse_result_summary = {
                        "rows": len(task.extracted_rows),
                        "parser_type": task.parser_type,
                        "confidence": str(task.confidence) if task.confidence is not None else None,
                    }
            elif source:
                source.parse_status = task.status
        except BusinessValidationError as exc:
            task.status = "failed"
            task.progress = 0
            task.error_message = str(exc)
            task.completed_at = datetime.now(UTC)
            if source:
                source.parse_status = "failed"
            self.db.commit()
            self.db.refresh(task)
            return task
        except Exception:
            task.status = "failed"
            task.progress = 0
            task.error_message = "文件解析失败，请确认文件未加密、未损坏并重试"
            task.completed_at = datetime.now(UTC)
            if source:
                source.parse_status = "failed"
            self.db.commit()
            self.db.refresh(task)
            return task
        self.db.commit()
        self.db.refresh(task)
        return task
