import csv
import io
import re
from abc import ABC, abstractmethod
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import load_workbook

SURVEY_DATE_PRECISION_KEY = "__survey_date_precision"


def serializable_value(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


class DocumentParser(ABC):
    """统一文档解析接口；后续 OCR、PDF 和手写表实现必须遵守同一输出契约。"""

    @abstractmethod
    def supports(self, suffix: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def parse(self, content: bytes, suffix: str) -> list[dict[str, Any]]:
        """返回以原始列名为键的逐行字典，不在解析阶段擅自修正测量值。"""
        raise NotImplementedError


class SpreadsheetParser(DocumentParser):
    def supports(self, suffix: str) -> bool:
        return suffix in {".xlsx", ".csv"}

    def parse(self, content: bytes, suffix: str) -> list[dict[str, Any]]:
        if not self.supports(suffix):
            raise ValueError(f"不支持的文件类型：{suffix}")
        if suffix == ".xlsx":
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            parsed_trees: list[dict[str, Any]] = []
            for sheet in workbook.worksheets:
                rows = list(sheet.iter_rows(values_only=True))
                if self._tree_sheet_score(rows) < 14:
                    continue
                parsed_trees.extend(self._parse_tree_inventory(rows, sheet.title))
            if parsed_trees:
                return parsed_trees
            return self._parse_flat_sheet(workbook.active)
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("gb18030", errors="replace")
        return [dict(row) for row in csv.DictReader(io.StringIO(text))]

    @classmethod
    def parse_text(cls, text: str) -> list[dict[str, Any]]:
        """解析从 Excel 复制出的制表符文本，也兼容逗号/分号分隔文本。"""
        cleaned = text.replace("\ufeff", "").strip()
        if not cleaned:
            return []
        lines = [line for line in cleaned.splitlines() if line.strip()]
        delimiter = "\t" if any("\t" in line for line in lines[:3]) else ","
        if delimiter == "," and any(";" in line for line in lines[:3]) and not any("," in line for line in lines[:3]):
            delimiter = ";"
        try:
            parsed = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter))
        except csv.Error:
            parsed = [[part.strip() for part in line.split(delimiter)] for line in lines]
        parsed = [row for row in parsed if any(str(value).strip() for value in row)]
        if not parsed:
            return []
        first = [cls._text(value) for value in parsed[0]]
        known_tokens = ("单木", "树种", "胸径", "树高", "枝下高", "冠幅", "坐标", "调查日期", "日期", "编号")
        has_header = any(any(token in value for token in known_tokens) for value in first)
        if not has_header:
            numeric_rows = parsed
            if len(first) == 1 and all(cls._is_number_row(row[0] if row else "") for row in numeric_rows):
                first = ["胸径"]
            elif len(first) >= 2 and all(cls._is_number_row(row[0] if row else "") and cls._is_number_row(row[1] if len(row) > 1 else "") for row in numeric_rows):
                first = ["X坐标", "Y坐标"] + [f"粘贴列{i}" for i in range(3, len(first) + 1)]
            else:
                first = [value or f"粘贴列{i + 1}" for i, value in enumerate(first)]
                has_header = True
        headers: list[str] = []
        for index, value in enumerate(first):
            header = value or f"粘贴列{index + 1}"
            if header in headers:
                header = f"{header}_{index + 1}"
            headers.append(header)
        data_rows = parsed[1:] if has_header else parsed
        return [
            {headers[index]: serializable_value(value) for index, value in enumerate(row) if index < len(headers)}
            for row in data_rows
            if any(str(value).strip() for value in row)
        ]

    @staticmethod
    def _is_number_row(value: Any) -> bool:
        return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", str(value).strip().replace(",", "")))

    @staticmethod
    def _text(value: Any) -> str:
        return str(value).replace("\u3000", " ").strip() if value not in (None, "") else ""

    @classmethod
    def _tree_sheet_score(cls, rows: list[tuple[Any, ...]]) -> int:
        sample = " ".join(cls._text(value) for row in rows[:80] for value in row)
        score = 0
        for token, weight in (("树种", 5), ("胸径", 5), ("树高", 4), ("枝下高", 2), ("冠幅", 2), ("X坐标", 3), ("Y坐标", 3), ("单木号", 3), ("编号", 2)):
            if token in sample:
                score += weight
        return score

    @classmethod
    def _parse_tree_inventory(cls, rows: list[tuple[Any, ...]], sheet_name: str = "") -> list[dict[str, Any]]:
        header_row = None
        for index, row in enumerate(rows[:60]):
            row_text = " ".join(cls._text(value) for value in row)
            if cls._tree_sheet_score([row]) >= 2 and any(
                token in row_text for token in ("树种", "胸径", "树高", "枝下高", "冠幅", "X坐标", "Y坐标", "单木号", "新号")
            ):
                header_row = index
                break
        if header_row is None:
            return []

        raw_header = list(rows[header_row])
        possible_subheader = list(rows[header_row + 1]) if header_row + 1 < len(rows) else []
        has_subheader = any(
            cls._is_year(value) or cls._text(value) in {"种类", "程度", "部位", "程度 部位", "程度　部位", "灾害情况", "是否采伐"}
            for value in possible_subheader
        )
        # 保留普通的首行表头工作簿，让原有字段映射界面继续显示用户列名。
        if header_row == 0 and not has_subheader:
            return []
        subheader = possible_subheader if has_subheader else []
        headers: list[str] = []
        current_group = ""
        for column, top_value in enumerate(raw_header):
            top = cls._text(top_value)
            sub = cls._text(subheader[column]) if column < len(subheader) else ""
            if top:
                current_group = top if top in {"胸径", "树高", "活枝下高", "冠幅", "东西冠径", "南北冠径"} else ""
            group = current_group
            if group and cls._is_year(sub):
                headers.append(f"{group}_{int(float(sub))}")
            else:
                headers.append(top or sub)

        def find_column(*names: str) -> int | None:
            for name in names:
                for index, value in enumerate(headers):
                    if value == name or name in value:
                        return index
            return None

        species_column = find_column("树种", "树种名称")
        species_code_column = find_column("树种代码", "树种编号")
        tree_code_column = find_column("新号", "单木号", "树号", "株号")
        sequence_column = find_column("编号", "序号", "记录编号")
        code_column = tree_code_column if tree_code_column is not None else sequence_column
        year_groups: dict[str, dict[int, int]] = {}
        for index, header in enumerate(headers):
            match = re.fullmatch(r"(胸径|树高|活枝下高|冠幅|东西冠径|南北冠径)_(20\d{2})", header)
            if match:
                year_groups.setdefault(match.group(1), {})[int(match.group(2))] = index
        # 年份优先取工作表名称（例如“2025年幼树调查表”）。部分原表的
        # 蓄积量列会写成“2026年蓄积”，那是计算口径，不应把调查日期改成 2026。
        simple_year = cls._sheet_year(rows, header_row, sheet_name)
        years = sorted(set().union(*(group.keys() for group in year_groups.values()))) or ([simple_year] if simple_year else [None])
        x_column = find_column("X", "X坐标", "横坐标", "东坐标")
        y_column = find_column("Y", "Y坐标", "纵坐标", "北坐标")
        east_crown_column = find_column("东西冠径", "东西冠幅", "冠幅东西径")
        north_crown_column = find_column("南北冠径", "南北冠幅", "冠幅南北径")
        crown_column = find_column("冠幅")
        tag_column = find_column("挂牌号", "挂号", "标签号")
        volume_column = find_column("蓄积量", "蓄积", "材积", "立木蓄积")
        year_volume_columns: dict[int, int] = {}
        for index, header in enumerate(headers):
            match = re.search(r"(20\d{2})年?(?:蓄积量|蓄积|材积|立木蓄积)", header)
            if match:
                year_volume_columns[int(match.group(1))] = index
        harvest_column = find_column("是否采伐", "采伐情况", "采伐")
        status_column = find_column("林木状态", "树木状态", "是否死亡", "存活状态")
        disaster_type_column = find_column("灾害情况", "灾害种类", "灾害类型", "灾害", "种类")
        disaster_degree_column = find_column("灾害程度", "程度")
        disaster_part_column = find_column("灾害部位", "部位")
        combined_disaster_column = find_column("程度 部位", "程度　部位")
        disaster_columns = [index for index, value in enumerate(headers) if any(token in value for token in ("灾害", "种类", "程度", "部位"))]
        default_plot_code = cls._find_plot_code(rows[:header_row])
        result: list[dict[str, Any]] = []
        for row in rows[header_row + (2 if has_subheader else 1) :]:
            values = list(row)
            if not any(value not in (None, "") for value in values):
                continue
            species = cls._cell(values, species_column)
            # 没有单木号/编号时不要在解析阶段伪造业务编号，由导入服务生成可追溯的临时编号。
            tree_code = cls._cell(values, code_column)
            for year in years:
                dbh_column = year_groups.get("胸径", {}).get(year)
                height_column = year_groups.get("树高", {}).get(year)
                dbh = cls._cell(values, dbh_column)
                height = cls._cell(values, height_column)
                if not year_groups:
                    dbh = cls._cell(values, find_column("胸径"))
                    height = cls._cell(values, find_column("树高"))
                status = cls._cell(values, status_column)
                harvest = cls._cell(values, harvest_column)
                selected_volume_column = year_volume_columns.get(year, volume_column)
                extra_values = (
                    status,
                    harvest,
                    cls._cell(values, selected_volume_column),
                    cls._cell(values, disaster_type_column),
                    cls._cell(values, disaster_degree_column),
                    cls._cell(values, disaster_part_column),
                )
                coordinates = (cls._cell(values, x_column), cls._cell(values, y_column))
                if dbh in (None, "") and height in (None, "") and not any(extra_values) and not any(coordinates):
                    continue
                crown = cls._cell(values, year_groups.get("冠幅", {}).get(year))
                if crown in (None, ""):
                    crown = cls._cell(values, crown_column)
                crown_east_west = cls._cell(values, year_groups.get("东西冠径", {}).get(year))
                crown_north_south = cls._cell(values, year_groups.get("南北冠径", {}).get(year))
                crown_east_west = crown_east_west if crown_east_west not in (None, "") else cls._cell(values, east_crown_column)
                crown_north_south = crown_north_south if crown_north_south not in (None, "") else cls._cell(values, north_crown_column)
                crown_east_west = crown_east_west if crown_east_west not in (None, "") else crown
                crown_north_south = crown_north_south if crown_north_south not in (None, "") else crown
                notes = " / ".join(filter(None, (cls._cell(values, index) for index in disaster_columns)))
                harvest_text = cls._text(harvest)
                status_text = cls._text(status)
                # 只有“林木状态/是否死亡”列明确标注死亡时才判定死亡；采伐列不能反推树木状态。
                # NA/死亡既可能出现在状态列，也可能只出现在某一期的测量列。
                # 只针对当前年份判断，避免把其他年份的 NA 扩散到整棵树。
                dead = cls._is_dead_marker(status_text) or any(
                    cls._is_dead_marker(value)
                    for value in (
                        dbh,
                        height,
                        cls._cell(values, year_groups.get("活枝下高", {}).get(year)),
                        crown,
                        crown_east_west,
                        crown_north_south,
                        cls._cell(values, selected_volume_column),
                    )
                )
                disaster_degree = cls._cell(values, disaster_degree_column)
                disaster_part = cls._cell(values, disaster_part_column)
                if combined_disaster_column is not None:
                    combined = cls._text(cls._cell(values, combined_disaster_column))
                    parts = [item for item in re.split(r"[\s,/、;；|]+", combined) if item]
                    if parts:
                        disaster_degree = disaster_degree or parts[0]
                    if len(parts) > 1:
                        disaster_part = disaster_part or parts[1]
                selected_columns = {
                    index
                    for index in (
                        species_column,
                        species_code_column,
                        tree_code_column,
                        sequence_column,
                        tag_column,
                        x_column,
                        y_column,
                        volume_column,
                        selected_volume_column,
                        harvest_column,
                        status_column,
                        disaster_type_column,
                        disaster_degree_column,
                        disaster_part_column,
                        combined_disaster_column,
                        dbh_column,
                        height_column,
                        year_groups.get("活枝下高", {}).get(year),
                        year_groups.get("冠幅", {}).get(year),
                        year_groups.get("东西冠径", {}).get(year),
                        year_groups.get("南北冠径", {}).get(year),
                        east_crown_column,
                        north_crown_column,
                        crown_column,
                    )
                    if index is not None
                }
                extra_data = {
                    str(headers[index]): serializable_value(values[index])
                    for index in range(min(len(headers), len(values)))
                    if index not in selected_columns and headers[index] and values[index] not in (None, "")
                }
                result.append(
                    {
                        "record_number": serializable_value(cls._cell(values, sequence_column)),
                        "tree_code": serializable_value(tree_code),
                        "species_name": serializable_value(species),
                        "diameter_at_breast_height": serializable_value(dbh),
                        "tree_height": serializable_value(height),
                        "crown_base_height": serializable_value(
                            cls._cell(values, year_groups.get("活枝下高", {}).get(year))
                        ),
                        "crown_width_east_west": serializable_value(crown_east_west),
                        "crown_width_north_south": serializable_value(crown_north_south),
                        "crown_width": serializable_value(crown),
                        "position_x": serializable_value(cls._cell(values, x_column)),
                        "position_y": serializable_value(cls._cell(values, y_column)),
                        "tree_status": "死亡" if dead else status_text,
                        "stand_volume": serializable_value(cls._cell(values, selected_volume_column)),
                        "harvest_status": harvest_text,
                        "disaster_degree": serializable_value(disaster_degree),
                        "plot_code": default_plot_code,
                        "species_code": serializable_value(cls._cell(values, species_code_column)),
                        "tag_code": serializable_value(cls._cell(values, tag_column)),
                        "survey_date": f"{year}-01-01" if year else None,
                        "disaster_type": serializable_value(cls._cell(values, disaster_type_column)),
                        "disaster_part": serializable_value(disaster_part),
                        "notes": notes,
                        # A wide yearly sheet contains a year, not an actual
                        # January 1 survey date. Keep the precision marker so
                        # the UI never displays a fabricated month/day.
                        "extra_data": {**extra_data, SURVEY_DATE_PRECISION_KEY: "year"} if year else extra_data,
                    }
                )
        return result

    @classmethod
    def _parse_flat_sheet(cls, sheet: Any) -> list[dict[str, Any]]:
        values = sheet.iter_rows(values_only=True)
        try:
            first_row = next(values)
        except StopIteration:
            return []
        headers = [cls._text(value) for value in first_row]
        return [
            {
                headers[index]: serializable_value(value)
                for index, value in enumerate(row)
                if index < len(headers) and headers[index]
            }
            for row in values
            if any(value not in (None, "") for value in row)
        ]

    @classmethod
    def _cell(cls, values: list[Any], index: int | None) -> Any:
        if index is None or index >= len(values):
            return None
        value = values[index]
        return cls._text(value) if isinstance(value, str) else value

    @classmethod
    def _is_dead_marker(cls, value: Any) -> bool:
        text = cls._text(value).casefold()
        return text in {"na", "n/a", "null", "死亡", "死木", "枯死", "枯立木", "dead", "dead tree", "已死亡"}

    @staticmethod
    def _is_year(value: Any) -> bool:
        try:
            year = int(float(value))
        except (TypeError, ValueError):
            return False
        return 1900 <= year <= 2200

    @classmethod
    def _sheet_year(cls, rows: list[tuple[Any, ...]], header_row: int, sheet_name: str = "") -> int | None:
        sheet_match = re.search(r"(20\d{2})年?", cls._text(sheet_name))
        if sheet_match:
            return int(sheet_match.group(1))
        # 只检查表头之前的说明文字；表头中的“2026年蓄积”不能代表调查年份。
        for row in rows[:header_row]:
            for value in row:
                match = re.search(r"(20\d{2})年", cls._text(value))
                if match:
                    return int(match.group(1))
        return None

    @classmethod
    def _find_plot_code(cls, rows: list[tuple[Any, ...]]) -> str:
        for row in rows:
            for value in row:
                text = cls._text(value)
                match = re.search(r"(?:样地号|样地)[:：]?\s*([A-Za-z0-9_-]+)", text)
                if match:
                    return match.group(1)
                match = re.search(r"[A-Za-z\u4e00-\u9fff]*20\d{2}[A-Za-z]{2}\d+", text)
                if match:
                    return match.group(0)
        return ""
