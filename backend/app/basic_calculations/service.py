"""林业基础数据公式计算服务。"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.basic_calculations.catalog import FORMULA_CATALOG, get_formula
from app.core.errors import BusinessValidationError, NotFoundError
from app.models.models import Plot, Tree, TreeObservation, User
from app.repositories.domain import DomainRepository


class BasicCalculationService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)

    @staticmethod
    def catalog(search: str = "", category: str = "") -> list[dict[str, Any]]:
        query = search.strip().casefold()
        return [
            dict(item)
            for item in FORMULA_CATALOG
            if (not category or item["category"] == category)
            and (
                not query
                or query in item["code"].casefold()
                or query in item["name"].casefold()
                or query in item["formula"].casefold()
                or query in item["explanation"].casefold()
                or query in item["source"].casefold()
            )
        ]

    def calculate(
        self,
        code: str,
        user: User,
        plot_id: str | None = None,
        inputs: dict[str, Any] | None = None,
        observation_mode: str = "latest",
        observation_ids: list[str] | None = None,
        include_dead: bool = False,
        species_name: str | None = None,
        tree_code: str | None = None,
        survey_date_from: date | None = None,
        survey_date_to: date | None = None,
    ) -> dict[str, Any]:
        formula = get_formula(code)
        if not formula:
            raise NotFoundError("林业基础计算公式")
        values = inputs or {}
        plot = self.repo.plot(plot_id, user) if plot_id else None
        if plot_id and not plot:
            raise NotFoundError("样地")
        rows: list[dict[str, Any]] = []
        skipped: list[str] = []
        if formula["data_mode"] == "plot":
            if not plot:
                raise BusinessValidationError("该公式需要先选择样地，再读取已导入的林木观测")
            rows, skipped = self._rows(plot, observation_mode, observation_ids, include_dead, species_name, tree_code, survey_date_from, survey_date_to)

        if code in {"forest_coverage_rate", "forest_green_rate", "afforestation_survival_rate", "afforestation_retention_rate"}:
            result, unit, details = self._calculate_input_rate(code, values)
            warnings: list[str] = []
        elif code == "basal_area":
            valid = self._numeric_rows(rows, "dbh")
            result = sum(math.pi / 4 * (item["dbh"] / 100) ** 2 for item in valid)
            unit, details, warnings = "m²", {"tree_count": len(valid), "per_tree": self._per_tree_basal(valid)}, []
            skipped += ["缺少有效胸径"] * (len(rows) - len(valid))
        elif code == "mean_basal_area":
            valid = self._numeric_rows(rows, "dbh")
            total = sum(math.pi / 4 * (item["dbh"] / 100) ** 2 for item in valid)
            result = total / len(valid) if valid else 0
            unit, details, warnings = "m²/株", {"tree_count": len(valid), "total_basal_area": total}, []
            skipped += ["缺少有效胸径"] * (len(rows) - len(valid))
        elif code == "stand_density":
            area_sqm = self._number(values, "plot_area_sqm", self._decimal_to_float(plot.plot_area if plot else None), required=True)
            if area_sqm <= 0:
                raise BusinessValidationError("样地面积必须大于 0 平方米")
            area_ha = area_sqm / 10000
            valid = [item for item in rows if item.get("tree_code")]
            result = len(valid) / area_ha
            unit, details, warnings = "株/ha", {"tree_count": len(valid), "plot_area_sqm": area_sqm, "area_ha": area_ha}, []
        elif code == "stand_closeness":
            area_sqm = self._number(values, "plot_area_sqm", self._decimal_to_float(plot.plot_area if plot else None), required=True)
            reference = self._number(values, "reference_basal_area_ha", required=True)
            if area_sqm <= 0 or reference <= 0:
                raise BusinessValidationError("样地面积和标准林分胸高断面积必须大于 0")
            valid = self._numeric_rows(rows, "dbh")
            total = sum(math.pi / 4 * (item["dbh"] / 100) ** 2 for item in valid)
            actual = total / (area_sqm / 10000)
            result = actual / reference * 100
            unit, details, warnings = "%", {"actual_basal_area_ha": actual, "reference_basal_area_ha": reference, "tree_count": len(valid)}, []
            skipped += ["缺少有效胸径"] * (len(rows) - len(valid))
        elif code == "volume_form_factor":
            factor = self._number(values, "form_factor", required=True)
            if factor <= 0 or factor > 1:
                raise BusinessValidationError("形数应大于 0 且不超过 1，请结合树种和规程核对")
            valid = self._numeric_rows(rows, "dbh", "height")
            per_tree = [math.pi / 4 * (item["dbh"] / 100) ** 2 * item["height"] * factor for item in valid]
            result = sum(per_tree)
            unit, details, warnings = "m³", {"tree_count": len(valid), "form_factor": factor, "per_tree": per_tree}, ["形数为用户输入参数，请结合树种、立地条件或地方材积表复核"]
            skipped += ["缺少有效胸径或树高"] * (len(rows) - len(valid))
        elif code == "log_volume_gb4814_small":
            length = self._number(values, "log_length_m", required=True)
            if length <= 0:
                raise BusinessValidationError("原木长度必须大于 0 米")
            valid = self._numeric_rows(rows, "dbh")
            per_tree = [0.7854 * length * (item["dbh"] + 0.45 * length + 0.2) ** 2 / 10000 for item in valid]
            result = sum(per_tree)
            unit, details, warnings = "m³", {"tree_count": len(valid), "log_length_m": length, "per_tree": per_tree}, ["当前以台账胸径代替原木小头直径作快速估算；正式计量请录入小头直径并按 GB/T 4814-2013 标准表核对", "14 cm 及以上请按标准表或适用公式核对"]
            skipped += ["缺少有效胸径"] * (len(rows) - len(valid))
        elif code == "height_curve_log":
            valid = self._numeric_rows(rows, "dbh", "height")
            if len(valid) < 2:
                raise BusinessValidationError("树高曲线至少需要 2 条同时具备胸径和树高的观测")
            a, b, r2 = self._log_regression(valid)
            prediction = None
            if "predict_dbh_cm" in values and str(values["predict_dbh_cm"]).strip() != "":
                dbh = self._number(values, "predict_dbh_cm", required=True)
                if dbh <= 0:
                    raise BusinessValidationError("预测胸径必须大于 0")
                prediction = a + b * math.log(dbh)
            result = {"a": a, "b": b, "r_squared": r2, "equation": f"H = {a:.6f} + {b:.6f} × ln(D)"}
            if prediction is not None:
                result["predicted_height_m"] = prediction
            unit, details, warnings = "m", {"tree_count": len(valid), "prediction": prediction}, []
            skipped += ["缺少有效胸径或树高"] * (len(rows) - len(valid))
        else:
            raise NotFoundError("林业基础计算公式")

        return {
            "formula": formula,
            "result": self._round_result(result),
            "result_unit": unit,
            "result_label": formula["result_label"],
            "input_values": values,
            "filters": {
                "species_name": species_name or None,
                "tree_code": tree_code or None,
                "survey_date_from": survey_date_from,
                "survey_date_to": survey_date_to,
            } if formula["data_mode"] == "plot" else None,
            "observation_mode": observation_mode if formula["data_mode"] == "plot" else None,
            "plot": {"id": plot.id, "plot_code": plot.plot_code, "plot_area_sqm": self._decimal_to_float(plot.plot_area)} if plot else None,
            "rows_used": details.get("tree_count") if formula["data_mode"] == "plot" else None,
            "rows_skipped": len(skipped),
            "skipped_reasons": self._reason_counts(skipped),
            "details": self._round_result(details),
            "warnings": warnings,
        }

    def _rows(
        self,
        plot: Plot,
        mode: str,
        observation_ids: list[str] | None,
        include_dead: bool,
        species_name: str | None,
        tree_code: str | None,
        survey_date_from: date | None,
        survey_date_to: date | None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        query = (
            select(Tree, TreeObservation)
            .join(TreeObservation, TreeObservation.tree_id == Tree.id)
            .where(Tree.plot_id == plot.id, Tree.deleted_at.is_(None))
            .order_by(TreeObservation.survey_date.desc())
        )
        if observation_ids:
            query = query.where(TreeObservation.id.in_(observation_ids))
        if species_name and species_name.strip():
            query = query.where(Tree.species_name == species_name.strip())
        if tree_code and tree_code.strip():
            query = query.where(Tree.tree_code == tree_code.strip())
        if survey_date_from:
            query = query.where(TreeObservation.survey_date >= survey_date_from)
        if survey_date_to:
            query = query.where(TreeObservation.survey_date <= survey_date_to)
        if survey_date_from and survey_date_to and survey_date_from > survey_date_to:
            raise BusinessValidationError("日期范围的开始日期不能晚于结束日期")
        pairs = list(self.db.execute(query).all())
        selected: list[tuple[Tree, TreeObservation]] = []
        if mode == "all":
            selected = pairs
        else:
            seen: set[str] = set()
            for tree, observation in pairs:
                if tree.id not in seen:
                    selected.append((tree, observation))
                    seen.add(tree.id)
        rows: list[dict[str, Any]] = []
        skipped: list[str] = []
        for tree, observation in selected:
            status = str(observation.tree_status or tree.current_status or "")
            if not include_dead and any(token in status for token in ("死", "枯死", "死亡")):
                skipped.append("标记死亡/枯死")
                continue
            rows.append({"tree_code": tree.tree_code, "dbh": self._decimal_to_float(observation.diameter_at_breast_height), "height": self._decimal_to_float(observation.tree_height), "survey_date": observation.survey_date})
        return rows, skipped

    @staticmethod
    def _numeric_rows(rows: list[dict[str, Any]], *fields: str) -> list[dict[str, Any]]:
        return [item for item in rows if all(isinstance(item.get(field), int | float) and math.isfinite(item[field]) and item[field] > 0 for field in fields)]

    @staticmethod
    def _per_tree_basal(rows: list[dict[str, Any]]) -> list[float]:
        return [math.pi / 4 * (item["dbh"] / 100) ** 2 for item in rows]

    @staticmethod
    def _log_regression(rows: list[dict[str, Any]]) -> tuple[float, float, float]:
        x = [math.log(item["dbh"]) for item in rows]
        y = [item["height"] for item in rows]
        mean_x, mean_y = sum(x) / len(x), sum(y) / len(y)
        denominator = sum((value - mean_x) ** 2 for value in x)
        if denominator == 0:
            raise BusinessValidationError("树高曲线的胸径不能全部相同")
        b = sum((x_i - mean_x) * (y_i - mean_y) for x_i, y_i in zip(x, y, strict=True)) / denominator
        a = mean_y - b * mean_x
        predicted = [a + b * value for value in x]
        total = sum((value - mean_y) ** 2 for value in y)
        residual = sum((actual - fitted) ** 2 for actual, fitted in zip(y, predicted, strict=True))
        r2 = 1 - residual / total if total else 1.0
        return a, b, r2

    @staticmethod
    def _calculate_input_rate(code: str, values: dict[str, Any]) -> tuple[float, str, dict[str, Any]]:
        if code == "forest_coverage_rate":
            numerator = BasicCalculationService._number(values, "forest_area", required=True)
            denominator = BasicCalculationService._number(values, "land_area", required=True)
        elif code == "forest_green_rate":
            numerator = sum(BasicCalculationService._number(values, key, required=True) for key in ("forest_area", "tree_cover_area", "shrub_cover_area"))
            denominator = BasicCalculationService._number(values, "land_area", required=True)
        else:
            key = "survived_plants" if code == "afforestation_survival_rate" else "preserved_plants"
            numerator = BasicCalculationService._number(values, key, required=True)
            denominator = BasicCalculationService._number(values, "planted_plants", required=True)
        if denominator <= 0 or numerator < 0:
            raise BusinessValidationError("分母必须大于 0，分子不能为负数")
        if numerator > denominator:
            raise BusinessValidationError("分子不能大于分母，请检查面积或株数口径")
        result = numerator / denominator * 100
        return result, "%", {"numerator": numerator, "denominator": denominator}

    @staticmethod
    def _number(values: dict[str, Any], key: str, default: float | None = None, required: bool = False) -> float:
        value = values.get(key, default)
        if value is None or str(value).strip() == "":
            if required:
                raise BusinessValidationError(f"请填写“{key}”")
            return 0.0
        try:
            number = float(Decimal(str(value)))
        except (InvalidOperation, ValueError):
            raise BusinessValidationError(f"参数“{key}”必须是数字") from None
        if not math.isfinite(number):
            raise BusinessValidationError(f"参数“{key}”必须是有限数字")
        return number

    @staticmethod
    def _decimal_to_float(value: Decimal | None) -> float | None:
        return float(value) if value is not None else None

    @staticmethod
    def _round_result(value: Any) -> Any:
        if isinstance(value, float):
            return round(value, 6)
        if isinstance(value, list):
            return [BasicCalculationService._round_result(item) for item in value]
        if isinstance(value, dict):
            return {key: BasicCalculationService._round_result(item) for key, item in value.items()}
        return value

    @staticmethod
    def _reason_counts(reasons: list[str]) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for reason in reasons:
            counts[reason] += 1
        return dict(counts)
