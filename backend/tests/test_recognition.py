import io
from decimal import Decimal

import httpx
import pytest
from pypdf import PdfWriter
from sqlalchemy import select

from app.core.errors import BusinessValidationError
from app.models.models import RecognitionTask
from app.recognition_engine.parsers import PdfTextTableParser, rows_from_text
from app.recognition_engine.providers import HttpOcrProvider
from app.recognition_engine.service import has_valid_signature


def test_document_signatures_and_text_table_parser():
    assert has_valid_signature(b"%PDF-1.7\n", ".pdf")
    assert has_valid_signature(b"\x89PNG\r\n\x1a\ncontent", ".png")
    assert has_valid_signature(b"\xff\xd8\xffcontent", ".jpg")
    assert has_valid_signature(b"RIFFxxxxWEBPcontent", ".webp")
    assert not has_valid_signature(b"not-a-pdf", ".pdf")
    assert not has_valid_signature(b"anything", ".bmp")
    rows = rows_from_text(
        "单木号  树种  胸径  树高  调查日期\n"
        "T-021  马尾松  22.5  13.6  2026-07-18\n"
        "T-022  杉木  18.2  11.4  2026-07-18"
    )
    assert len(rows) == 2
    assert rows[0]["胸径"] == "22.5"
    assert rows_from_text("单木号,树种,胸径\nT-01,杉木,18.2")[0]["树种"] == "杉木"

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    stream = io.BytesIO()
    writer.write(stream)
    parsed = PdfTextTableParser().parse(stream.getvalue())
    assert parsed.page_count == 1
    assert parsed.rows == []


def test_http_ocr_provider_contract(monkeypatch):
    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: FakeResponse({"rows": [{"单木号": "T-01"}], "confidence": 1.2}),
    )
    result = HttpOcrProvider("https://ocr.test", "secret", 10).recognize(
        "sheet.png", b"image", "image/png"
    )
    assert result.confidence == 1.0
    assert result.rows[0]["单木号"] == "T-01"

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: FakeResponse({"rows": "invalid"}),
    )
    with pytest.raises(BusinessValidationError, match="rows"):
        HttpOcrProvider("https://ocr.test", "", 10).recognize("sheet.png", b"image", "image/png")

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: FakeResponse({"rows": [], "confidence": "bad"}),
    )
    with pytest.raises(BusinessValidationError, match="置信度"):
        HttpOcrProvider("https://ocr.test", "", 10).recognize("sheet.png", b"image", "image/png")

    def connection_error(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", connection_error)
    with pytest.raises(BusinessValidationError, match="调用失败"):
        HttpOcrProvider("https://ocr.test", "", 10).recognize("sheet.png", b"image", "image/png")


def test_image_recognition_requires_provider_then_converts_to_import(
    client, auth_headers, seeded, db
):
    created = client.post(
        "/api/recognition-tasks",
        data={"project_id": seeded["project"].id, "plot_id": seeded["plot"].id},
        files={"file": ("field-sheet.png", b"\x89PNG\r\n\x1a\ncontent", "image/png")},
        headers=auth_headers,
    )
    assert created.status_code == 201
    task_data = created.json()["data"]
    assert task_data["status"] == "provider_required"
    assert task_data["provider"] == "unconfigured"
    listed = client.get("/api/recognition-tasks", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == task_data["id"]
    assert client.get(
        f"/api/recognition-tasks/{task_data['id']}/preview", headers=auth_headers
    ).json()["data"] == []
    retried = client.post(
        f"/api/recognition-tasks/{task_data['id']}/retry", headers=auth_headers
    )
    assert retried.status_code == 200
    assert retried.json()["data"]["status"] == "provider_required"

    db.expire_all()
    task = db.scalar(select(RecognitionTask).where(RecognitionTask.id == task_data["id"]))
    task.status = "ready"
    task.provider = "test_fixture"
    task.confidence = Decimal("0.8750")
    task.extracted_rows = [
        {
            "单木号": "T-031",
            "树种": "马尾松",
            "胸径": "23.4",
            "树高": "14.2",
            "调查日期": "2026-07-20",
        }
    ]
    db.commit()

    converted = client.post(
        f"/api/recognition-tasks/{task.id}/to-import", headers=auth_headers
    )
    assert converted.status_code == 200
    batch = converted.json()["data"]
    assert batch["total_rows"] == 1
    assert batch["mapping"]["胸径"] == "diameter_at_breast_height"
    preview = client.get(f"/api/imports/{batch['id']}/preview", headers=auth_headers)
    assert preview.json()["data"][0]["raw_data"]["单木号"] == "T-031"
    repeated = client.post(
        f"/api/recognition-tasks/{task.id}/to-import", headers=auth_headers
    )
    assert repeated.json()["data"]["id"] == batch["id"]
    assert client.post(
        f"/api/recognition-tasks/{task.id}/retry", headers=auth_headers
    ).status_code == 409


def test_recognition_rejects_mismatched_file_content(client, auth_headers, seeded):
    response = client.post(
        "/api/recognition-tasks",
        data={"project_id": seeded["project"].id, "plot_id": seeded["plot"].id},
        files={"file": ("fake.pdf", b"this is not a pdf", "application/pdf")},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert "扩展名" in response.json()["detail"]
