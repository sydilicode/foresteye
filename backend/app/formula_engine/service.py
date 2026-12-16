from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessValidationError, ConflictError, NotFoundError
from app.formula_engine.engine import FormulaEngine
from app.models.models import (
    FormulaCalculation,
    FormulaDefinition,
    Plot,
    Project,
    Tree,
    TreeObservation,
    User,
)
from app.repositories.domain import DomainRepository
from app.schemas.schemas import FormulaInput


class FormulaService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)
        self.engine = FormulaEngine()

    def list_formulas(self, status: str | None = None) -> list[FormulaDefinition]:
        query = select(FormulaDefinition)
        if status:
            query = query.where(FormulaDefinition.review_status == status)
        return list(
            self.db.scalars(
                query.order_by(FormulaDefinition.updated_at.desc(), FormulaDefinition.formula_code)
            )
        )

    def create(self, payload: FormulaInput, user: User) -> FormulaDefinition:
        self._validate_payload(payload)
        data = payload.model_dump()
        data["parameters"] = {key: str(value) for key, value in payload.parameters.items()}
        formula = FormulaDefinition(**data, created_by=user.id)
        self.db.add(formula)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("相同公式编码和标准版本已存在") from exc
        self.db.refresh(formula)
        return formula

    def update(self, formula_id: str, payload: FormulaInput, user: User) -> FormulaDefinition:
        formula = self.get(formula_id)
        if formula.review_status in {"approved", "retired"}:
            raise ConflictError("已批准或停用的公式不可原地修改，请新建版本")
        self._validate_payload(payload)
        data = payload.model_dump()
        data["parameters"] = {key: str(value) for key, value in payload.parameters.items()}
        for field, value in data.items():
            setattr(formula, field, value)
        formula.review_status = "draft"
        formula.review_reason = ""
        formula.reviewed_by = None
        formula.reviewed_at = None
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("相同公式编码和标准版本已存在") from exc
        return formula

    def get(self, formula_id: str) -> FormulaDefinition:
        formula = self.db.get(FormulaDefinition, formula_id)
        if not formula:
            raise NotFoundError("公式")
        return formula

    def submit(self, formula_id: str) -> FormulaDefinition:
        formula = self.get(formula_id)
        if formula.review_status not in {"draft", "rejected"}:
            raise ConflictError("只有草稿或已退回公式可以提交审核")
        self._validate_definition(formula)
        formula.review_status = "pending_review"
        formula.review_reason = ""
        self.db.commit()
        return formula

    def review(self, formula_id: str, action: str, reason: str, user: User) -> FormulaDefinition:
        formula = self.get(formula_id)
        if formula.review_status != "pending_review":
            raise ConflictError("只有待审核公式可以执行审核")
        formula.review_status = "approved" if action == "approve" else "rejected"
        formula.review_reason = reason
        formula.reviewed_by = user.id
        formula.reviewed_at = datetime.now(UTC)
        self.db.commit()
        return formula

    def retire(self, formula_id: str, reason: str, user: User) -> FormulaDefinition:
        formula = self.get(formula_id)
        if formula.review_status != "approved":
            raise ConflictError("只有已批准公式可以停用")
        formula.review_status = "retired"
        formula.review_reason = reason
        formula.reviewed_by = user.id
        formula.reviewed_at = datetime.now(UTC)
        self.db.commit()
        return formula

    def test(self, expression: str, required_fields: list[str], parameters: dict[str, Any], inputs: dict[str, Any], rounding_rule: str) -> Decimal:
        if set(required_fields) - set(inputs):
            raise BusinessValidationError("测试输入缺少公式所需字段")
        variables = {field: inputs[field] for field in required_fields}
        variables.update(parameters)
        try:
            result = self.engine.calculate(expression, variables)
            return self.engine.round_result(result, rounding_rule)
        except ValueError as exc:
            raise BusinessValidationError(str(exc)) from exc

    def preview(self, observation_id: str, formula_id: str | None, user: User) -> dict[str, Any]:
        context = self._observation_context(observation_id, user)
        formula = self._select_formula(context, formula_id)
        inputs = self._inputs(formula, context["observation"])
        warnings = self._range_warnings(formula, context["observation"])
        variables = dict(inputs)
        variables.update(formula.parameters)
        try:
            raw_result = self.engine.calculate(formula.expression, variables)
            result = self.engine.round_result(raw_result, formula.rounding_rule)
        except ValueError as exc:
            raise BusinessValidationError(str(exc)) from exc
        if result <= 0:
            raise BusinessValidationError("材积计算结果必须大于 0，请检查公式、参数和输入范围")
        return {
            "formula": formula,
            "observation": context["observation"],
            "tree": context["tree"],
            "inputs": inputs,
            "warnings": warnings,
            "result": result,
            "result_unit": formula.result_unit,
        }

    def calculate(
        self,
        observation_id: str,
        formula_id: str | None,
        confirm_out_of_range: bool,
        user: User,
    ) -> FormulaCalculation:
        preview = self.preview(observation_id, formula_id, user)
        if preview["warnings"] and not confirm_out_of_range:
            raise BusinessValidationError(
                "观测值超出公式适用范围，需要明确确认后才能计算",
                [{"field": "applicability", "message": item} for item in preview["warnings"]],
            )
        formula = preview["formula"]
        calculation = FormulaCalculation(
            observation_id=observation_id,
            formula_id=formula.id,
            formula_version=formula.standard_version,
            input_values={key: str(value) for key, value in preview["inputs"].items()},
            result=preview["result"],
            result_unit=formula.result_unit,
            applicability_warnings=preview["warnings"],
            calculation_status="confirmed_out_of_range" if preview["warnings"] else "calculated",
            calculated_by=user.id,
        )
        self.db.add(calculation)
        self.db.commit()
        self.db.refresh(calculation)
        return calculation

    def calculations(self, observation_id: str, user: User) -> list[FormulaCalculation]:
        if not self.repo.observation(observation_id, user):
            raise NotFoundError("观测记录")
        return list(
            self.db.scalars(
                select(FormulaCalculation)
                .where(FormulaCalculation.observation_id == observation_id)
                .order_by(FormulaCalculation.calculated_at.desc())
            )
        )

    def calculate_plot(
        self,
        plot_id: str,
        formula_id: str | None,
        confirm_out_of_range: bool,
        user: User,
    ) -> dict[str, Any]:
        plot = self.repo.plot(plot_id, user)
        if not plot:
            raise NotFoundError("样地")
        latest_dates = (
            select(
                TreeObservation.tree_id,
                func.max(TreeObservation.survey_date).label("latest_date"),
            )
            .join(Tree, Tree.id == TreeObservation.tree_id)
            .where(Tree.plot_id == plot.id)
            .group_by(TreeObservation.tree_id)
            .subquery()
        )
        observation_ids = list(
            self.db.scalars(
                select(TreeObservation.id).join(
                    latest_dates,
                    and_(
                        TreeObservation.tree_id == latest_dates.c.tree_id,
                        TreeObservation.survey_date == latest_dates.c.latest_date,
                    ),
                )
            )
        )
        calculations: list[FormulaCalculation] = []
        errors: list[dict[str, str]] = []
        for observation_id in observation_ids:
            try:
                calculations.append(
                    self.calculate(
                        observation_id, formula_id, confirm_out_of_range, user
                    )
                )
            except (BusinessValidationError, NotFoundError) as exc:
                errors.append({"observation_id": observation_id, "detail": exc.detail})
        return {
            "total": len(observation_ids),
            "calculated": len(calculations),
            "failed": len(errors),
            "calculation_ids": [item.id for item in calculations],
            "errors": errors[:100],
        }

    def _validate_payload(self, payload: FormulaInput) -> None:
        expected_fields = {"one_variable": 1, "two_variable": 2}
        expected = expected_fields.get(payload.formula_type)
        if expected is not None and len(payload.required_fields) != expected:
            raise BusinessValidationError(
                f"{payload.formula_type} 公式必须配置 {expected} 个观测输入字段"
            )
        if payload.effective_date and payload.expiry_date and payload.effective_date > payload.expiry_date:
            raise BusinessValidationError("公式生效日期不能晚于失效日期")
        for minimum, maximum, label in (
            (payload.dbh_min, payload.dbh_max, "胸径"),
            (payload.height_min, payload.height_max, "树高"),
        ):
            if minimum is not None and maximum is not None and minimum > maximum:
                raise BusinessValidationError(f"{label}最小值不能大于最大值")
        variables = set(payload.required_fields) | set(payload.parameters)
        if set(payload.required_fields) & set(payload.parameters):
            raise BusinessValidationError("公式参数名称不能与观测字段重复")
        try:
            self.engine.validate(payload.expression, variables)
            self.engine.round_result(Decimal("1"), payload.rounding_rule)
        except ValueError as exc:
            raise BusinessValidationError(str(exc)) from exc

    def _validate_definition(self, formula: FormulaDefinition) -> None:
        payload = FormulaInput.model_validate(
            {column.name: getattr(formula, column.name) for column in formula.__table__.columns}
        )
        self._validate_payload(payload)

    def _observation_context(self, observation_id: str, user: User) -> dict[str, Any]:
        observation = self.repo.observation(observation_id, user)
        if not observation:
            raise NotFoundError("观测记录")
        tree = self.db.get(Tree, observation.tree_id)
        plot = self.db.get(Plot, tree.plot_id) if tree else None
        project = self.db.get(Project, plot.project_id) if plot else None
        if not tree or not plot or not project:
            raise NotFoundError("观测上下文")
        return {"observation": observation, "tree": tree, "plot": plot, "project": project}

    def _select_formula(self, context: dict[str, Any], formula_id: str | None) -> FormulaDefinition:
        if formula_id:
            formula = self.get(formula_id)
            candidates = [formula]
        else:
            candidates = list(
                self.db.scalars(
                    select(FormulaDefinition).where(FormulaDefinition.review_status == "approved")
                )
            )
        matching = [formula for formula in candidates if self._is_applicable(formula, context)]
        if not matching:
            raise BusinessValidationError("没有匹配且已审核通过的公式，系统未执行计算")
        matching.sort(key=self._specificity, reverse=True)
        return matching[0]

    @staticmethod
    def _is_applicable(formula: FormulaDefinition, context: dict[str, Any]) -> bool:
        observation: TreeObservation = context["observation"]
        tree: Tree = context["tree"]
        plot: Plot = context["plot"]
        project: Project = context["project"]
        if formula.review_status != "approved":
            return False
        if formula.effective_date and observation.survey_date < formula.effective_date:
            return False
        if formula.expiry_date and observation.survey_date > formula.expiry_date:
            return False
        if formula.applicable_region and not set(formula.applicable_region) & {
            project.province,
            project.city,
            project.county,
        }:
            return False
        if formula.applicable_species and not set(formula.applicable_species) & {
            tree.species_code,
            tree.species_name,
        }:
            return False
        return not formula.forest_origin or formula.forest_origin == plot.forest_origin

    @staticmethod
    def _specificity(formula: FormulaDefinition) -> tuple[int, date, datetime]:
        score = sum(
            [
                bool(formula.applicable_region),
                bool(formula.applicable_species),
                bool(formula.forest_origin),
                formula.dbh_min is not None or formula.dbh_max is not None,
                formula.height_min is not None or formula.height_max is not None,
            ]
        )
        effective = formula.effective_date or date.min
        return score, effective, formula.created_at

    @staticmethod
    def _inputs(formula: FormulaDefinition, observation: TreeObservation) -> dict[str, Any]:
        inputs: dict[str, Any] = {}
        missing: list[str] = []
        for field in formula.required_fields:
            value = getattr(observation, field, None)
            if value is None:
                missing.append(field)
            else:
                inputs[field] = value
        if missing:
            raise BusinessValidationError(f"观测记录缺少公式输入：{', '.join(missing)}")
        return inputs

    @staticmethod
    def _range_warnings(formula: FormulaDefinition, observation: TreeObservation) -> list[str]:
        warnings: list[str] = []
        dbh = observation.diameter_at_breast_height
        height = observation.tree_height
        if formula.dbh_min is not None and dbh < formula.dbh_min:
            warnings.append(f"胸径 {dbh} cm 低于公式下限 {formula.dbh_min} cm")
        if formula.dbh_max is not None and dbh > formula.dbh_max:
            warnings.append(f"胸径 {dbh} cm 高于公式上限 {formula.dbh_max} cm")
        if formula.height_min is not None and height < formula.height_min:
            warnings.append(f"树高 {height} m 低于公式下限 {formula.height_min} m")
        if formula.height_max is not None and height > formula.height_max:
            warnings.append(f"树高 {height} m 高于公式上限 {formula.height_max} m")
        return warnings
