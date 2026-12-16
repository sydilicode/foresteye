from io import BytesIO

from openpyxl import Workbook

from app.import_engine.parsers import SpreadsheetParser


def test_sheet_year_wins_over_volume_column_year() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "2025年幼树调查表"
    sheet.append(["幼树调查表"])
    sheet.append(["序号", "树种", "胸径", "树高", "2026年蓄积"])
    sheet.append([2402, "忍冬", 2.5, 4.9, 0.0016])

    buffer = BytesIO()
    workbook.save(buffer)
    rows = SpreadsheetParser().parse(buffer.getvalue(), ".xlsx")

    assert len(rows) == 1
    assert rows[0]["survey_date"] == "2025-01-01"
    assert rows[0]["extra_data"]["__survey_date_precision"] == "year"
    assert rows[0]["stand_volume"] == 0.0016


def test_wide_year_columns_expand_one_observation_per_year() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "样地检尺记录表1"
    sheet.append(["森林可持续经营样地林木检尺记录表"])
    sheet.append(["序号", "新号", "树种", "胸径", None, None, None, "树高", None, None, None, "2010年蓄积", "2015年蓄积", "2020年蓄积", "2025年蓄积"])
    sheet.append([None, None, None, 2010, 2015, 2020, 2025, 2010, 2015, 2020, 2025, None, None, None, None])
    sheet.append([1, 63001, "油松", 26.6, 27.1, 28, 30.1, 21.6, 22, 22.5, 23.2, 0.5, 0.6, 0.7, 0.8])

    buffer = BytesIO()
    workbook.save(buffer)
    rows = SpreadsheetParser().parse(buffer.getvalue(), ".xlsx")

    assert [(row["tree_code"], row["survey_date"]) for row in rows] == [
        (63001, "2010-01-01"),
        (63001, "2015-01-01"),
        (63001, "2020-01-01"),
        (63001, "2025-01-01"),
    ]
    assert [row["stand_volume"] for row in rows] == [0.5, 0.6, 0.7, 0.8]
    assert {row["extra_data"]["__survey_date_precision"] for row in rows} == {"year"}


def test_paste_text_accepts_partial_measurements() -> None:
    rows = SpreadsheetParser.parse_text("单木号\t胸径\tX坐标\tY坐标\n63001\t26.6\t12.5\t24.0")
    assert rows == [{"单木号": "63001", "胸径": "26.6", "X坐标": "12.5", "Y坐标": "24.0"}]


def test_paste_text_accepts_only_one_numeric_column() -> None:
    rows = SpreadsheetParser.parse_text("胸径\n26.6\n27.1")
    assert rows == [{"胸径": "26.6"}, {"胸径": "27.1"}]


def test_xlsx_inventory_accepts_only_coordinates_without_species() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["X坐标", "Y坐标"])
    sheet.append([12.5, 24.0])
    buffer = BytesIO()
    workbook.save(buffer)
    rows = SpreadsheetParser().parse(buffer.getvalue(), ".xlsx")
    assert len(rows) == 1
    assert rows[0]["X坐标"] == 12.5
    assert rows[0]["Y坐标"] == 24.0
