from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "HIGH_RISK": 2, "ERROR": 3}
ALLOWED_OPERATORS = {
    "equal",
    "not_equal",
    "greater_than",
    "greater_than_or_equal",
    "less_than",
    "less_than_or_equal",
    "between",
    "is_empty",
    "is_not_empty",
    "changed_from_history",
    "decreased_from_history",
    "annual_growth_greater_than",
    "percentage_change_greater_than",
}


@dataclass(frozen=True)
class ValidationFinding:
    passed: bool
    severity: str
    rule_code: str
    field_name: str
    message: str
    current_value: Any = None
    historical_value: Any = None
    difference: Any = None
    suggested_value: Any = None
    suggestion: str = ""
    block_submission: bool = False
    require_reason: bool = False

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key, value in result.items():
            if isinstance(value, Decimal | date | datetime):
                result[key] = str(value)
        return result


def decimal_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


class ValidationEngine:
    """纯业务校验器：不依赖 HTTP 和数据库，也不执行用户提供的代码。"""

    numeric_fields = {
        "diameter_at_breast_height": "胸径",
        "tree_height": "树高",
        "crown_width_east_west": "东西冠径",
        "crown_width_north_south": "南北冠径",
        "crown_width": "冠幅",
        "crown_base_height": "枝下高",
        "stand_volume": "蓄积量",
    }

    def validate_record(
        self,
        record: dict[str, Any],
        previous: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        rules: list[dict[str, Any]] | None = None,
    ) -> list[ValidationFinding]:
        previous = previous or {}
        context = context or {}
        findings: list[ValidationFinding] = []
        findings.extend(self._required_and_physical(record, context))
        findings.extend(self._history(record, previous, context))
        findings.extend(self._distribution(record, context))
        for rule in rules or []:
            if self.rule_applies(rule, record, context) and self.evaluate_expression(
                rule["condition_expression"], record, previous, context
            ):
                findings.append(
                    ValidationFinding(
                        passed=False,
                        severity=rule["severity"],
                        rule_code=rule["rule_code"],
                        field_name=rule["target_field"],
                        message=rule["message_template"],
                        current_value=record.get(rule["target_field"]),
                        suggestion=rule.get("suggestion_template", ""),
                        block_submission=bool(rule.get("block_submission")),
                        require_reason=bool(rule.get("require_reason")),
                    )
                )
        return sorted(findings, key=lambda item: SEVERITY_ORDER[item.severity], reverse=True)

    def validate_field(
        self,
        field_name: str,
        value: Any,
        record: dict[str, Any],
        previous: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
    ) -> list[ValidationFinding]:
        merged = {**record, field_name: value}
        return [
            finding
            for finding in self.validate_record(merged, previous, context)
            if finding.field_name in {field_name, "record"}
        ]

    def _required_and_physical(self, record: dict[str, Any], context: dict[str, Any] | None = None) -> list[ValidationFinding]:
        context = context or {}
        result: list[ValidationFinding] = []
        required = {"tree_code": "单木号", "species_name": "树种"}
        if not context.get("allow_partial_import") and not self._is_dead_record(record):
            required.update({"survey_date": "调查日期", "diameter_at_breast_height": "胸径", "tree_height": "树高"})
        for field, label in required.items():
            if record.get(field) in (None, ""):
                result.append(self._error("REQUIRED", field, f"{label}不能为空", record.get(field)))

        for field, label in self.numeric_fields.items():
            raw = record.get(field)
            if raw in (None, ""):
                continue
            value = decimal_or_none(raw)
            if value is None:
                result.append(self._error("NUMERIC_FORMAT", field, f"{label}必须是可识别的数字", raw))
                continue
            if field in {"diameter_at_breast_height", "tree_height"} and value <= 0:
                result.append(self._error("POSITIVE_REQUIRED", field, f"{label}必须大于0", value))
            if field.startswith("crown_width") and value < 0:
                result.append(self._error("NON_NEGATIVE", field, f"{label}不得为负数", value))
            if field == "crown_base_height" and value < 0:
                result.append(self._error("NON_NEGATIVE", field, f"{label}不得为负数", value))

        height = decimal_or_none(record.get("tree_height"))
        base_height = decimal_or_none(record.get("crown_base_height"))
        if height is not None and base_height is not None and base_height >= height:
            result.append(
                self._error(
                    "CROWN_BASE_ABOVE_HEIGHT",
                    "crown_base_height",
                    f"枝下高 {base_height} m 大于等于树高 {height} m，必须严格小于树高，请检查测量值或单位",
                    base_height,
                )
            )
        survey_date = self._date(record.get("survey_date"))
        if survey_date and survey_date > date.today():
            result.append(self._error("FUTURE_DATE", "survey_date", "调查日期不能晚于当前日期", survey_date))
        return result

    @staticmethod
    def _is_dead_record(record: dict[str, Any]) -> bool:
        markers = {"na", "n/a", "null", "死亡", "死木", "枯死", "枯立木", "dead", "dead tree", "已死亡"}
        status_values = (record.get("tree_status"), record.get("health_status"), record.get("harvest_status"), record.get("notes"))
        if any(isinstance(value, str) and value.strip().casefold() in markers for value in status_values):
            return True
        return not record.get("diameter_at_breast_height") and not record.get("tree_height") and any(
            isinstance(value, str) and value.strip().casefold() in markers for value in record.values()
        )

    def _history(
        self, record: dict[str, Any], previous: dict[str, Any], context: dict[str, Any]
    ) -> list[ValidationFinding]:
        if not previous:
            return []
        result: list[ValidationFinding] = []
        current_date = self._date(record.get("survey_date"))
        previous_date = self._date(previous.get("survey_date"))
        years = None
        if current_date and previous_date and current_date > previous_date:
            years = Decimal(str((current_date - previous_date).days)) / Decimal("365.2425")

        comparisons = [
            ("diameter_at_breast_height", "胸径", Decimal(str(context.get("dbh_annual_growth_limit", 5)))),
            ("tree_height", "树高", Decimal(str(context.get("height_annual_growth_limit", 3)))),
        ]
        for field, label, annual_limit in comparisons:
            current = decimal_or_none(record.get(field))
            historical = decimal_or_none(previous.get(field))
            if current is None or historical is None:
                continue
            difference = current - historical
            if difference < 0:
                result.append(
                    ValidationFinding(
                        False,
                        "HIGH_RISK",
                        f"{field.upper()}_DECREASED",
                        field,
                        f"本次{label}为 {current}，上次为 {historical}，本期减少 {abs(difference)}。请核对单木编号、测量位置、单位或小数点。",
                        current,
                        historical,
                        difference,
                        suggestion="如现场复核无误，请选择异常原因后提交审核",
                        require_reason=True,
                    )
                )
            if years and years > 0 and difference / years > annual_limit:
                annual_growth = (difference / years).quantize(Decimal("0.01"))
                result.append(
                    ValidationFinding(
                        False,
                        "HIGH_RISK",
                        f"{field.upper()}_ANNUAL_GROWTH",
                        field,
                        f"按实际间隔 {years.quantize(Decimal('0.01'))} 年折算，{label}年增长量 {annual_growth} 超过当前规则阈值 {annual_limit}。",
                        current,
                        historical,
                        difference,
                        suggestion="请检查调查日期、单位和测量位置",
                        require_reason=True,
                    )
                )
        current_base = decimal_or_none(record.get("crown_base_height"))
        historical_base = decimal_or_none(previous.get("crown_base_height"))
        if current_base is not None and historical_base is not None and current_base < historical_base:
            difference = current_base - historical_base
            result.append(
                ValidationFinding(
                    False,
                    "WARNING",
                    "CROWN_BASE_HEIGHT_DECREASED",
                    "crown_base_height",
                    f"本次枝下高 {current_base} m 小于往年 {historical_base} m，请复核测量位置和单位",
                    current_base,
                    historical_base,
                    difference,
                    suggestion="请确认是否为同一测量基准；如确有变化可保留并备注",
                )
            )
        current_crown = decimal_or_none(record.get("crown_width"))
        historical_crown = decimal_or_none(previous.get("crown_width"))
        if current_crown is not None and historical_crown is not None and historical_crown > 0:
            lower_bound = historical_crown * Decimal("0.5")
            upper_bound = historical_crown * Decimal("1.5")
            if current_crown < lower_bound or current_crown > upper_bound:
                difference = current_crown - historical_crown
                result.append(
                    ValidationFinding(
                        False,
                        "WARNING",
                        "CROWN_WIDTH_HISTORY_OUTLIER",
                        "crown_width",
                        f"本次冠幅 {current_crown} m 与往年 {historical_crown} m 相比变化超过 50%，请检查冠径、单位或小数点",
                        current_crown,
                        historical_crown,
                        difference,
                        suggestion="请复核东西冠径、南北冠径及冠幅记录；确认无误后可保留",
                    )
                )
        if record.get("species_name") and previous.get("species_name") and record["species_name"] != previous["species_name"]:
            result.append(
                ValidationFinding(
                    False,
                    "HIGH_RISK",
                    "SPECIES_CHANGED",
                    "species_name",
                    f"树种由“{previous['species_name']}”变更为“{record['species_name']}”，请核实单木编号或历史档案。",
                    record["species_name"],
                    previous["species_name"],
                    require_reason=True,
                )
            )
        return result

    def _distribution(self, record: dict[str, Any], context: dict[str, Any]) -> list[ValidationFinding]:
        result: list[ValidationFinding] = []
        dbh = decimal_or_none(record.get("diameter_at_breast_height"))
        median_dbh = decimal_or_none(context.get("plot_median_dbh"))
        if dbh and dbh >= 100:
            suggested = (dbh / Decimal("10")).quantize(Decimal("0.1"))
            if Decimal("5") <= suggested <= Decimal("80") and (median_dbh is None or suggested <= median_dbh * 3):
                result.append(
                    ValidationFinding(
                        False,
                        "HIGH_RISK",
                        "DBH_DECIMAL_SHIFT",
                        "diameter_at_breast_height",
                        f"胸径 {dbh} cm 明显偏大，可能遗漏小数点。系统不会自动修改。",
                        dbh,
                        suggested_value=suggested,
                        suggestion=f"建议改为 {suggested} cm，或保留当前值并填写原因",
                        require_reason=True,
                    )
                )
        height = decimal_or_none(record.get("tree_height"))
        base_height = decimal_or_none(record.get("crown_base_height"))
        if height and height > Decimal("80"):
            result.append(
                ValidationFinding(
                    False,
                    "WARNING",
                    "HEIGHT_OUTLIER",
                    "tree_height",
                    f"树高 {height} m 超出常见调查范围，请检查是否把厘米当成米或遗漏小数点。",
                    height,
                    suggested_value=(height / Decimal("10")).quantize(Decimal("0.1")),
                    suggestion="请结合原始记录核对单位",
                )
            )
        if height is not None and base_height is not None and Decimal("0") < base_height < height and base_height > height * Decimal("0.8"):
            result.append(
                ValidationFinding(
                    False,
                    "WARNING",
                    "CROWN_BASE_HEIGHT_COMMON_RANGE",
                    "crown_base_height",
                    f"枝下高 {base_height} m 接近树高 {height} m，超出常见的树高 80% 范围，请检查测量值",
                    base_height,
                    suggested_value=(height * Decimal("0.8")).quantize(Decimal("0.01")),
                    suggestion="请复核枝下高、树高及计量单位",
                )
            )
        crown_width = decimal_or_none(record.get("crown_width"))
        if height is not None and crown_width is not None and crown_width > height * Decimal("1.5"):
            result.append(
                ValidationFinding(
                    False,
                    "WARNING",
                    "CROWN_WIDTH_OUTLIER",
                    "crown_width",
                    f"冠幅 {crown_width} m 超出树高 {height} m 的 1.5 倍，请检查冠径单位或小数点",
                    crown_width,
                    suggestion="请复核东西冠径、南北冠径和冠幅单位",
                )
            )
        return result

    def validate_expression(self, expression: dict[str, Any]) -> None:
        if not isinstance(expression, dict) or not expression:
            raise ValueError("规则表达式必须是非空对象")
        if "all" in expression or "any" in expression:
            key = "all" if "all" in expression else "any"
            children = expression[key]
            if not isinstance(children, list) or not children:
                raise ValueError(f"{key} 必须是非空数组")
            for child in children:
                self.validate_expression(child)
            return
        required = {"field", "operator"}
        if not required.issubset(expression):
            raise ValueError("叶子条件必须包含 field 和 operator")
        if expression["operator"] not in ALLOWED_OPERATORS:
            raise ValueError(f"不支持的操作符：{expression['operator']}")

    def evaluate_expression(
        self,
        expression: dict[str, Any],
        record: dict[str, Any],
        previous: dict[str, Any],
        context: dict[str, Any],
    ) -> bool:
        self.validate_expression(expression)
        if "all" in expression:
            return all(self.evaluate_expression(item, record, previous, context) for item in expression["all"])
        if "any" in expression:
            return any(self.evaluate_expression(item, record, previous, context) for item in expression["any"])
        field = expression["field"]
        operator = expression["operator"]
        current = record.get(field)
        expected = expression.get("value")
        historical = previous.get(field)
        if operator == "is_empty":
            return current in (None, "")
        if operator == "is_not_empty":
            return current not in (None, "")
        if operator == "changed_from_history":
            return historical not in (None, "") and current != historical
        current_number = decimal_or_none(current)
        expected_number = decimal_or_none(expected)
        historical_number = decimal_or_none(historical)
        if operator == "decreased_from_history":
            return current_number is not None and historical_number is not None and current_number < historical_number
        if operator == "annual_growth_greater_than":
            years = decimal_or_none(context.get("interval_years"))
            return bool(
                current_number is not None
                and historical_number is not None
                and years
                and years > 0
                and expected_number is not None
                and (current_number - historical_number) / years > expected_number
            )
        if operator == "percentage_change_greater_than":
            if current_number is None or not historical_number or expected_number is None:
                return False
            return abs((current_number - historical_number) / historical_number * 100) > expected_number
        if operator == "equal":
            return current == expected or (current_number is not None and current_number == expected_number)
        if operator == "not_equal":
            return not self.evaluate_expression({**expression, "operator": "equal"}, record, previous, context)
        if current_number is None:
            return False
        if operator == "between":
            bounds = expression.get("value", [])
            return len(bounds) == 2 and Decimal(str(bounds[0])) <= current_number <= Decimal(str(bounds[1]))
        if expected_number is None:
            return False
        operations = {
            "greater_than": lambda: current_number > expected_number,
            "greater_than_or_equal": lambda: current_number >= expected_number,
            "less_than": lambda: current_number < expected_number,
            "less_than_or_equal": lambda: current_number <= expected_number,
        }
        return operations[operator]()

    def rule_applies(self, rule: dict[str, Any], record: dict[str, Any], context: dict[str, Any]) -> bool:
        today = self._date(record.get("survey_date")) or date.today()
        effective = self._date(rule.get("effective_date"))
        expiry = self._date(rule.get("expiry_date"))
        if not rule.get("enabled", True) or (effective and today < effective) or (expiry and today > expiry):
            return False
        scopes = [
            (rule.get("applicable_species") or [], record.get("species_name")),
            (rule.get("applicable_region") or [], context.get("province")),
            (rule.get("applicable_forest_origin") or [], context.get("forest_origin")),
        ]
        return all(not allowed or value in allowed for allowed, value in scopes)

    @staticmethod
    def _error(code: str, field: str, message: str, value: Any) -> ValidationFinding:
        return ValidationFinding(False, "ERROR", code, field, message, value, block_submission=True)

    @staticmethod
    def _date(value: Any) -> date | None:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value[:10])
            except ValueError:
                return None
        return None
