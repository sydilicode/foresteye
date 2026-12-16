from datetime import date
from decimal import Decimal

import pytest

from app.formula_engine import FormulaEngine
from app.import_engine.service import ImportService
from app.validation_engine.engine import ValidationEngine


@pytest.fixture
def engine():
    return ValidationEngine()


def base_record(**overrides):
    return {
        "tree_code": "T-002",
        "species_name": "马尾松",
        "survey_date": "2026-06-12",
        "diameter_at_breast_height": 21.8,
        "tree_height": 13.1,
        "crown_width_east_west": 4.2,
        "crown_width_north_south": 3.9,
        "crown_base_height": 5.8,
        **overrides,
    }


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("diameter_at_breast_height", 0, "胸径必须大于0"),
        ("diameter_at_breast_height", -10, "胸径必须大于0"),
        ("tree_height", 0, "树高必须大于0"),
        ("crown_width_east_west", -1, "东西冠径不得为负数"),
    ],
)
def test_physical_errors(engine, field, value, message):
    findings = engine.validate_record(base_record(**{field: value}))
    assert any(item.severity == "ERROR" and message in item.message for item in findings)


def test_crown_base_cannot_exceed_tree_height(engine):
    findings = engine.validate_record(base_record(tree_height=12, crown_base_height=15))
    assert any(item.rule_code == "CROWN_BASE_ABOVE_HEIGHT" and item.block_submission for item in findings)


def test_crown_base_must_be_strictly_below_tree_height_and_warns_near_upper_range(engine):
    equal_findings = engine.validate_record(base_record(tree_height=12, crown_base_height=12))
    assert any(item.rule_code == "CROWN_BASE_ABOVE_HEIGHT" and item.block_submission for item in equal_findings)
    range_findings = engine.validate_record(base_record(tree_height=10, crown_base_height=8.5))
    assert any(item.rule_code == "CROWN_BASE_HEIGHT_COMMON_RANGE" and item.severity == "WARNING" for item in range_findings)


def test_crown_base_and_crown_width_history_changes_are_warned(engine):
    findings = engine.validate_record(
        base_record(crown_base_height=4, crown_width=2),
        base_record(survey_date="2025-06-12", crown_base_height=6, crown_width=5),
    )
    assert any(item.rule_code == "CROWN_BASE_HEIGHT_DECREASED" and item.severity == "WARNING" for item in findings)
    assert any(item.rule_code == "CROWN_WIDTH_HISTORY_OUTLIER" and item.severity == "WARNING" for item in findings)


def test_dbh_decrease_contains_history_difference_and_requires_reason(engine):
    findings = engine.validate_record(
        base_record(diameter_at_breast_height=18.2),
        base_record(survey_date="2025-06-12", diameter_at_breast_height=20.5),
    )
    issue = next(item for item in findings if item.rule_code == "DIAMETER_AT_BREAST_HEIGHT_DECREASED")
    assert issue.severity == "HIGH_RISK"
    assert issue.historical_value == Decimal("20.5")
    assert issue.difference == Decimal("-2.3")
    assert issue.require_reason is True


def test_annual_growth_uses_actual_interval(engine):
    findings = engine.validate_record(
        base_record(survey_date="2026-06-12", diameter_at_breast_height=27),
        base_record(survey_date="2025-12-12", diameter_at_breast_height=20),
        {"dbh_annual_growth_limit": 5},
    )
    assert any(item.rule_code == "DIAMETER_AT_BREAST_HEIGHT_ANNUAL_GROWTH" for item in findings)


def test_species_change_is_high_risk(engine):
    findings = engine.validate_record(base_record(species_name="杉木"), base_record(species_name="马尾松"))
    assert any(item.rule_code == "SPECIES_CHANGED" and item.require_reason for item in findings)


def test_decimal_shift_suggestion_is_never_silent(engine):
    findings = engine.validate_record(base_record(diameter_at_breast_height=186), context={"plot_median_dbh": 20})
    issue = next(item for item in findings if item.rule_code == "DBH_DECIMAL_SHIFT")
    assert issue.suggested_value == Decimal("18.6")
    assert issue.current_value == Decimal("186")


def test_safe_rule_expression_scope_and_effective_dates(engine):
    rule = {
        "enabled": True,
        "rule_code": "REGION_SPECIES_RULE",
        "severity": "WARNING",
        "target_field": "diameter_at_breast_height",
        "condition_expression": {"all": [{"field": "diameter_at_breast_height", "operator": "greater_than", "value": 30}]},
        "applicable_species": ["马尾松"],
        "applicable_region": ["浙江省"],
        "applicable_forest_origin": [],
        "effective_date": date(2026, 1, 1),
        "expiry_date": date(2026, 12, 31),
    }
    assert engine.rule_applies(rule, base_record(), {"province": "浙江省"})
    assert not engine.rule_applies(rule, base_record(species_name="杉木"), {"province": "浙江省"})
    assert not engine.rule_applies(rule, base_record(survey_date="2027-01-01"), {"province": "浙江省"})


def test_rejects_arbitrary_operator(engine):
    with pytest.raises(ValueError, match="不支持的操作符"):
        engine.validate_expression({"field": "x", "operator": "eval", "value": "__import__('os')"})


def test_unit_conversion_and_alias_mapping(db):
    service = ImportService(db)
    mapping = service.auto_mapping(["单木号", "DBH", "树高", "东西冠幅"])
    assert mapping["DBH"] == "diameter_at_breast_height"
    normalized = service._normalize(
        {"DBH": "186 mm", "树高": "1250 cm"},
        {"DBH": "diameter_at_breast_height", "树高": "tree_height"},
    )
    assert normalized["diameter_at_breast_height"] == "18.6"
    assert normalized["tree_height"] == "12.5"


def test_normalize_partial_data_keeps_measurements_without_fake_supplemental_values(db):
    service = ImportService(db)
    normalized = service._normalize(
        {"胸径": "26.6", "X坐标": "12.5", "Y坐标": "24.0"},
        {"胸径": "diameter_at_breast_height", "X坐标": "position_x", "Y坐标": "position_y"},
        "导入-批次-2",
    )
    assert normalized["diameter_at_breast_height"] == "26.6"
    assert normalized["position_x"] == "12.5"
    assert normalized["position_y"] == "24.0"
    assert normalized["tree_code"] == "导入-批次-2"
    assert normalized["species_name"] == ""


def test_import_calculates_crown_width_from_crown_diameters(db):
    service = ImportService(db)
    normalized = service._normalize(
        {"东西冠径": "4.2", "南北冠径": "3.8"},
        {"东西冠径": "crown_width_east_west", "南北冠径": "crown_width_north_south"},
    )
    assert normalized["crown_width"] == "4.0"


def test_formula_engine_allows_only_safe_arithmetic():
    formula = FormulaEngine()
    assert formula.calculate("a * d ** 2 * h", {"a": "0.00005", "d": 20, "h": 12}) == Decimal("0.2400000")
    with pytest.raises(ValueError, match="不允许"):
        formula.calculate("__import__('os').system('whoami')", {"d": 20})
