import io
import re
from dataclasses import dataclass
from typing import Any

from pypdf import PdfReader


@dataclass(frozen=True)
class PdfParseResult:
    rows: list[dict[str, Any]]
    page_count: int
    text_length: int


def _cells(line: str) -> list[str]:
    stripped = line.strip()
    if "\t" in stripped:
        return [cell.strip() for cell in stripped.split("\t")]
    if "," in stripped or "，" in stripped:
        return [cell.strip() for cell in re.split(r"[,，]", stripped)]
    return [cell.strip() for cell in re.split(r"\s{2,}", stripped)]


def rows_from_text(text: str) -> list[dict[str, str]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for header_index, line in enumerate(lines):
        headers = _cells(line)
        if len(headers) < 3 or len(set(headers)) != len(headers):
            continue
        data_rows: list[dict[str, str]] = []
        for candidate in lines[header_index + 1 :]:
            values = _cells(candidate)
            if len(values) != len(headers):
                if data_rows:
                    break
                continue
            data_rows.append(dict(zip(headers, values, strict=True)))
        if data_rows:
            return data_rows
    return []


class PdfTextTableParser:
    def parse(self, content: bytes) -> PdfParseResult:
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return PdfParseResult(
            rows=rows_from_text(text),
            page_count=len(reader.pages),
            text_length=len(text),
        )
