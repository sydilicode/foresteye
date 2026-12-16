from dataclasses import dataclass
from typing import Any

import httpx

from app.core.errors import BusinessValidationError


@dataclass(frozen=True)
class ProviderResult:
    rows: list[dict[str, Any]]
    confidence: float | None
    raw_result: dict[str, Any]


class HttpOcrProvider:
    def __init__(self, url: str, api_key: str, timeout_seconds: int):
        self.url = url
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def recognize(self, filename: str, content: bytes, content_type: str) -> ProviderResult:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            response = httpx.post(
                self.url,
                headers=headers,
                files={"file": (filename, content, content_type)},
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise BusinessValidationError("OCR 服务调用失败，请检查服务地址、凭据和网络连接") from exc
        rows = payload.get("rows") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise BusinessValidationError("OCR 服务响应缺少有效的 rows 数组")
        confidence = payload.get("confidence")
        if confidence is not None:
            try:
                confidence = max(0.0, min(1.0, float(confidence)))
            except (TypeError, ValueError) as exc:
                raise BusinessValidationError("OCR 服务返回了无效的置信度") from exc
        return ProviderResult(rows=rows, confidence=confidence, raw_result=payload)
