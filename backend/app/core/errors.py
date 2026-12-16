from typing import Any


class AppError(Exception):
    def __init__(self, detail: str, code: str, status_code: int, errors: list[dict[str, Any]] | None = None):
        self.detail = detail
        self.code = code
        self.status_code = status_code
        self.errors = errors or []
        super().__init__(detail)


class NotFoundError(AppError):
    def __init__(self, resource: str):
        super().__init__(f"未找到{resource}", "NOT_FOUND", 404)


class ConflictError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail, "CONFLICT", 409)


class PermissionDeniedError(AppError):
    def __init__(self, detail: str = "当前账号无权执行此操作"):
        super().__init__(detail, "FORBIDDEN", 403)


class BusinessValidationError(AppError):
    def __init__(self, detail: str, errors: list[dict[str, Any]] | None = None):
        super().__init__(detail, "VALIDATION_ERROR", 422, errors)

