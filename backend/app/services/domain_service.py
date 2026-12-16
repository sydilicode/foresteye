import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BusinessValidationError, ConflictError, NotFoundError, PermissionDeniedError
from app.models.models import (
    DataChangeLog,
    FormulaCalculation,
    Plot,
    Project,
    ProjectMember,
    Tree,
    TreeObservation,
    User,
    ValidationIssue,
)
from app.repositories.domain import DomainRepository
from app.schemas.schemas import (
    ObservationBatchDateRequest,
    ObservationInput,
    PlotCreate,
    PlotUpdate,
    ProjectCreate,
    ProjectUpdate,
    ReviewRequest,
    TreeBatchNumberRequest,
    TreeCreate,
    TreeUpdate,
)
from app.validation_engine.engine import ValidationEngine


def model_dict(instance: Any, exclude: set[str] | None = None) -> dict[str, Any]:
    excluded = exclude or set()
    return {
        column.name: getattr(instance, column.name)
        for column in instance.__table__.columns
        if column.name not in excluded
    }


class DomainService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DomainRepository(db)
        self.engine = ValidationEngine()

    @staticmethod
    def _calculated_crown_width(east_west: Decimal | None, north_south: Decimal | None) -> Decimal | None:
        if east_west is None or north_south is None:
            return None
        return (east_west + north_south) / Decimal("2")

    def list_projects(self, user: User) -> list[Project]:
        return list(self.db.scalars(self.repo.accessible_projects_query(user).order_by(Project.updated_at.desc())))

    def create_project(self, data: ProjectCreate, user: User) -> Project:
        project = Project(**data.model_dump(), owner_id=user.id)
        self.db.add(project)
        self.db.flush()
        self.db.add(ProjectMember(project_id=project.id, user_id=user.id, responsibility="owner"))
        self._commit_conflict("项目编码已存在")
        return project

    def update_project(self, project_id: str, data: ProjectUpdate, user: User, source_ip: str = "") -> Project:
        project = self.get_project(project_id, user)
        for field, value in data.model_dump().items():
            old = getattr(project, field)
            if old != value:
                setattr(project, field, value)
                self._audit("projects", project.id, field, old, value, "编辑项目资料", user, source_ip)
        self._commit_conflict("项目编码已存在")
        self.db.refresh(project)
        return project

    def get_project(self, project_id: str, user: User) -> Project:
        project = self.repo.project(project_id, user)
        if not project:
            raise NotFoundError("项目")
        return project

    def delete_project(self, project_id: str, user: User, source_ip: str = "") -> Project:
        project = self.get_project(project_id, user)
        project.deleted_at = datetime.now(UTC)
        project.status = "deleted"
        self._audit("projects", project.id, "deleted_at", None, project.deleted_at, "删除项目", user, source_ip)
        self._audit("projects", project.id, "status", "active", project.status, "删除项目", user, source_ip)
        self.db.commit()
        self.db.refresh(project)
        return project

    def list_plots(self, project_id: str, user: User) -> list[Plot]:
        self.get_project(project_id, user)
        return list(self.db.scalars(select(Plot).where(Plot.project_id == project_id, Plot.deleted_at.is_(None)).order_by(Plot.plot_code)))

    def create_plot(self, project_id: str, data: PlotCreate, user: User) -> Plot:
        self.get_project(project_id, user)
        plot = Plot(project_id=project_id, **data.model_dump())
        self.db.add(plot)
        self._commit_conflict("同一项目内样地号不能重复")
        return plot

    def update_plot(self, plot_id: str, data: PlotUpdate, user: User, source_ip: str = "") -> Plot:
        plot = self._plot(plot_id, user)
        for field, value in data.model_dump().items():
            old = getattr(plot, field)
            if old != value:
                setattr(plot, field, value)
                self._audit("plots", plot.id, field, old, value, "编辑样地资料", user, source_ip)
        self._commit_conflict("同一项目内样地号不能重复")
        self.db.refresh(plot)
        return plot

    def delete_plot(self, plot_id: str, user: User, source_ip: str = "") -> Plot:
        plot = self._plot(plot_id, user)
        plot.deleted_at = datetime.now(UTC)
        self._audit("plots", plot.id, "deleted_at", None, plot.deleted_at, "删除样地", user, source_ip)
        self.db.commit()
        self.db.refresh(plot)
        return plot

    def list_trees(
        self,
        plot_id: str,
        user: User,
        search: str = "",
        sort_by: str = "tree_code",
        sort_order: str = "asc",
    ) -> list[dict[str, Any]]:
        self._plot(plot_id, user)
        query = select(Tree).where(Tree.plot_id == plot_id, Tree.deleted_at.is_(None))
        cleaned_search = search.strip()
        if cleaned_search:
            query = query.where(Tree.tree_code.ilike(f"%{cleaned_search}%"))
        trees = list(self.db.scalars(query))
        observations = []
        if trees:
            observations = list(
                self.db.scalars(
                    select(TreeObservation)
                    .where(TreeObservation.tree_id.in_([tree.id for tree in trees]))
                    .order_by(TreeObservation.survey_date.desc())
                )
            )
        latest_by_tree: dict[str, TreeObservation] = {}
        for observation in observations:
            latest_by_tree.setdefault(observation.tree_id, observation)
        result = []
        for tree in trees:
            latest = latest_by_tree.get(tree.id)
            result.append({**model_dict(tree), "latest_observation": model_dict(latest) if latest else None})
        reverse = sort_order == "desc"
        if sort_by == "survey_date":
            dated = [item for item in result if item["latest_observation"] and item["latest_observation"].get("survey_date")]
            undated = [item for item in result if not (item["latest_observation"] and item["latest_observation"].get("survey_date"))]
            dated.sort(key=lambda item: str(item["latest_observation"]["survey_date"]), reverse=reverse)
            result = [*dated, *undated]
        elif sort_by == "record_number":
            result.sort(key=lambda item: self._natural_sort_key(item.get("record_number")), reverse=reverse)
        else:
            result.sort(key=lambda item: self._natural_sort_key(item.get("tree_code")), reverse=reverse)
        return result

    @staticmethod
    def _natural_sort_key(value: Any) -> list[Any]:
        """让 2、10、11 按编号顺序排列，同时兼容 F4600 等字母编号和空编号。"""
        text = str(value or "").strip().casefold()
        if not text:
            return (1, ((0, ""),))
        chunks: list[tuple[int, int | str]] = []
        for part in re.split(r"(\d+)", text):
            if not part:
                continue
            chunks.append((1, int(part)) if part.isdigit() else (0, part))
        return (0, tuple(chunks))

    @staticmethod
    def _visible_extra_data(value: Any) -> dict[str, Any]:
        """隐藏旧版本遗留的按年份展开字段，避免与正式观测列重复显示。"""
        if not isinstance(value, dict):
            return {}
        metrics = ("胸径", "树高", "枝下高", "活枝下高", "冠幅", "东西冠径", "南北冠径", "蓄积")
        standard_fields = {
            "survey_date", "diameter_at_breast_height", "tree_height", "crown_base_height",
            "crown_width_east_west", "crown_width_north_south", "crown_width", "stand_volume",
            "tree_age", "health_status", "tree_status", "harvest_status", "disaster_type",
            "disaster_degree", "disaster_part", "notes",
            "待补录胸径", "待补录树高", "待补录枝下高", "待补录东西冠径", "待补录南北冠径",
            "待补录冠幅", "待补录蓄积量",
        }
        return {
            str(key): item
            for key, item in value.items()
            if str(key) not in standard_fields
            and str(key) != "__survey_date_precision"
            and not (re.search(r"20\d{2}", str(key)) and any(metric in str(key) for metric in metrics))
        }

    @staticmethod
    def _pending_observation_view(tree: Tree) -> dict[str, Any] | None:
        """把没有调查日期、暂存于单木扩展字段的导入测量值显示为台账观测列。

        数据库的正式观测要求调查日期不能为空；对只有胸径/树高等测量值的导入行，
        导入服务会保留原值而不伪造日期。台账仍应显示这些原值，而不是让它们消失。
        """
        extras = tree.extra_data if isinstance(tree.extra_data, dict) else {}
        fields = (
            "survey_date",
            "diameter_at_breast_height",
            "tree_height",
            "crown_base_height",
            "crown_width_east_west",
            "crown_width_north_south",
            "crown_width",
            "stand_volume",
            "tree_age",
            "health_status",
            "tree_status",
            "harvest_status",
            "disaster_type",
            "disaster_degree",
            "disaster_part",
            "notes",
        )
        aliases = {
            "diameter_at_breast_height": "待补录胸径",
            "tree_height": "待补录树高",
            "crown_base_height": "待补录枝下高",
            "crown_width_east_west": "待补录东西冠径",
            "crown_width_north_south": "待补录南北冠径",
            "crown_width": "待补录冠幅",
            "stand_volume": "待补录蓄积量",
        }
        values = {
            field: extras.get(field) if extras.get(field) not in (None, "") else extras.get(aliases.get(field, ""))
            for field in fields
        }
        if not any(values.get(field) not in (None, "") for field in fields):
            return None
        return {
            "id": "",
            **values,
            "survey_date": values.get("survey_date"),
            "tree_status": values.get("tree_status") or tree.current_status or "活立木",
            "review_status": "draft",
            "extra_data": {},
        }

    def _observation_view_data(self, observation: TreeObservation) -> dict[str, Any]:
        data = model_dict(observation)
        raw_extra = observation.extra_data if isinstance(observation.extra_data, dict) else {}
        data["survey_date_precision"] = raw_extra.get("__survey_date_precision") or "day"
        if observation.crown_width is None:
            data["crown_width"] = self._calculated_crown_width(
                observation.crown_width_east_west,
                observation.crown_width_north_south,
            )
        data["extra_data"] = self._visible_extra_data(observation.extra_data)
        return data

    def list_observation_rows(
        self,
        plot_id: str,
        user: User,
        search: str = "",
        species_name: str = "",
        sort_by: str = "tree_code",
        sort_order: str = "asc",
        page: int | None = None,
        per_page: int | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        """按“单木 + 观测年份”返回台账行，不把多年观测压缩成最新一行。"""
        self._plot(plot_id, user)
        query = select(Tree).where(Tree.plot_id == plot_id, Tree.deleted_at.is_(None))
        cleaned_search = search.strip()
        if cleaned_search:
            query = query.where(
                or_(
                    Tree.tree_code.ilike(f"%{cleaned_search}%"),
                    Tree.record_number.ilike(f"%{cleaned_search}%"),
                )
            )
        cleaned_species = species_name.strip()
        if cleaned_species:
            query = query.where(Tree.species_name == cleaned_species)
        if page is not None and per_page is not None and sort_by in {"tree_code", "record_number"}:
            return self._list_observation_rows_page(query, sort_by, sort_order, page, per_page)
        trees = list(self.db.scalars(query))
        if not trees:
            return {"items": [], "total": 0, "row_total": 0, "tree_count": 0, "page": page, "per_page": per_page} if page is not None and per_page is not None else []
        observations = list(
            self.db.scalars(
                select(TreeObservation)
                .where(TreeObservation.tree_id.in_([tree.id for tree in trees]))
                .order_by(TreeObservation.survey_date.asc())
            )
        )
        observations_by_tree: dict[str, list[TreeObservation]] = {}
        for observation in observations:
            observations_by_tree.setdefault(observation.tree_id, []).append(observation)
        result: list[dict[str, Any]] = []
        for tree in trees:
            tree_data = model_dict(tree)
            tree_data["extra_data"] = self._visible_extra_data(tree_data.get("extra_data"))
            tree_observations = observations_by_tree.get(tree.id, [])
            if tree_observations:
                result.extend(
                    {
                        **tree_data,
                        "latest_observation": self._observation_view_data(observation),
                    }
                    for observation in tree_observations
                )
            else:
                # 只有胸径/树高但缺少日期的导入行没有正式 observation，
                # 这里仍以观测列返回原始值，保证导入预览与数据台账一致。
                result.append({**tree_data, "latest_observation": self._pending_observation_view(tree)})
        reverse = sort_order == "desc"
        if sort_by == "survey_date":
            dated = [item for item in result if item["latest_observation"] and item["latest_observation"].get("survey_date")]
            undated = [item for item in result if not (item["latest_observation"] and item["latest_observation"].get("survey_date"))]
            dated.sort(key=lambda item: str(item["latest_observation"]["survey_date"]), reverse=reverse)
            result = [*dated, *undated]
        elif sort_by == "record_number":
            result.sort(
                key=lambda item: (
                    self._natural_sort_key(item.get("record_number")),
                    str((item.get("latest_observation") or {}).get("survey_date") or ""),
                ),
                reverse=reverse,
            )
        else:
            result.sort(
                key=lambda item: (
                    self._natural_sort_key(item.get("tree_code")),
                    str((item.get("latest_observation") or {}).get("survey_date") or ""),
                ),
                reverse=reverse,
            )
        if page is None or per_page is None:
            return result
        total = len(result)
        start = (page - 1) * per_page
        return {"items": result[start : start + per_page], "total": len({item["id"] for item in result}), "row_total": total, "tree_count": len({item["id"] for item in result}), "page": page, "per_page": per_page}

    def _list_observation_rows_page(
        self,
        query: Any,
        sort_by: str,
        sort_order: str,
        page: int,
        per_page: int,
    ) -> dict[str, Any]:
        """Return one bounded tree page and only its observations.

        This path is used by the browser ledger. It avoids materializing every
        historical observation for a large plot; the legacy list path remains
        available to full exports and callers that explicitly need all rows.
        """
        trees = list(self.db.scalars(query))
        reverse = sort_order == "desc"
        if sort_by == "record_number":
            trees.sort(key=lambda item: (self._natural_sort_key(item.record_number), self._natural_sort_key(item.tree_code)), reverse=reverse)
        else:
            trees.sort(key=lambda item: (self._natural_sort_key(item.tree_code), self._natural_sort_key(item.record_number)), reverse=reverse)
        tree_count = len(trees)
        tree_id_query = query.with_only_columns(Tree.id).order_by(None).subquery()
        observation_count = int(
            self.db.scalar(select(func.count(TreeObservation.id)).where(TreeObservation.tree_id.in_(select(tree_id_query.c.id)))) or 0
        )
        observed_tree_count = int(
            self.db.scalar(select(func.count(func.distinct(TreeObservation.tree_id))).where(TreeObservation.tree_id.in_(select(tree_id_query.c.id)))) or 0
        )
        total = observation_count + tree_count - observed_tree_count
        row_start = (page - 1) * per_page
        row_end = row_start + per_page
        row_counts: dict[str, int] = {
            tree_id: count
            for tree_id, count in self.db.execute(
                select(TreeObservation.tree_id, func.count(TreeObservation.id))
                .where(TreeObservation.tree_id.in_(select(tree_id_query.c.id)))
                .group_by(TreeObservation.tree_id)
            ).all()
        }
        page_trees: list[Tree] = []
        cursor = 0
        first_selected_offset = 0
        for tree in trees:
            tree_rows = row_counts.get(tree.id, 0) or 1
            next_cursor = cursor + tree_rows
            if next_cursor > row_start and cursor < row_end:
                if not page_trees:
                    first_selected_offset = max(0, row_start - cursor)
                page_trees.append(tree)
            cursor = next_cursor
            if cursor >= row_end:
                break
        if not page_trees:
            return {"items": [], "total": tree_count, "row_total": total, "tree_count": tree_count, "page": page, "per_page": per_page}
        page_ids = [tree.id for tree in page_trees]
        observations = list(
            self.db.scalars(
                select(TreeObservation)
                .where(TreeObservation.tree_id.in_(page_ids))
                .order_by(TreeObservation.survey_date.asc())
            )
        )
        observations_by_tree: dict[str, list[TreeObservation]] = {}
        for observation in observations:
            observations_by_tree.setdefault(observation.tree_id, []).append(observation)
        items: list[dict[str, Any]] = []
        for tree in page_trees:
            tree_data = model_dict(tree)
            tree_data["extra_data"] = self._visible_extra_data(tree_data.get("extra_data"))
            tree_observations = observations_by_tree.get(tree.id, [])
            if tree_observations:
                items.extend(
                    {**tree_data, "latest_observation": self._observation_view_data(observation)}
                    for observation in (reversed(tree_observations) if reverse else tree_observations)
                )
            else:
                items.append({**tree_data, "latest_observation": self._pending_observation_view(tree)})
        return {"items": items[first_selected_offset : first_selected_offset + per_page], "total": tree_count, "row_total": total, "tree_count": tree_count, "page": page, "per_page": per_page}

    def locate_observation_row(
        self,
        plot_id: str,
        user: User,
        tree_id: str,
        sort_by: str = "tree_code",
        sort_order: str = "asc",
        per_page: int = 200,
    ) -> dict[str, Any]:
        """Find the ledger page containing a tree without changing the legacy list API."""
        self._plot(plot_id, user)
        base_query = select(Tree).where(Tree.plot_id == plot_id, Tree.deleted_at.is_(None))
        target = self.db.scalar(base_query.where(Tree.id == tree_id))
        if not target:
            raise NotFoundError("单木档案")

        # Date sorting depends on the latest observation, so use the existing
        # canonical row builder for this less common locator path.
        if sort_by == "survey_date":
            rows = self.list_observation_rows(plot_id, user, sort_by=sort_by, sort_order=sort_order)
            target_index = next((index for index, row in enumerate(rows) if row.get("id") == tree_id), 0)
            return {
                "tree_id": tree_id,
                "page": target_index // per_page + 1,
                "row_index": target_index % per_page,
                "row_total": len(rows),
                "tree_count": len({row.get("id") for row in rows}),
                "per_page": per_page,
            }

        trees = list(self.db.scalars(base_query))
        reverse = sort_order == "desc"
        if sort_by == "record_number":
            trees.sort(
                key=lambda item: (self._natural_sort_key(item.record_number), self._natural_sort_key(item.tree_code)),
                reverse=reverse,
            )
        else:
            trees.sort(
                key=lambda item: (self._natural_sort_key(item.tree_code), self._natural_sort_key(item.record_number)),
                reverse=reverse,
            )
        tree_id_query = base_query.with_only_columns(Tree.id).order_by(None).subquery()
        row_counts = {
            row_tree_id: int(count)
            for row_tree_id, count in self.db.execute(
                select(TreeObservation.tree_id, func.count(TreeObservation.id))
                .where(TreeObservation.tree_id.in_(select(tree_id_query.c.id)))
                .group_by(TreeObservation.tree_id)
            ).all()
        }
        cursor = 0
        target_offset = 0
        for tree in trees:
            if tree.id == tree_id:
                target_offset = cursor
                break
            cursor += row_counts.get(tree.id, 0) or 1
        total = int(
            self.db.scalar(
                select(func.count(TreeObservation.id)).where(
                    TreeObservation.tree_id.in_(select(tree_id_query.c.id))
                )
            )
            or 0
        )
        observed_tree_count = int(
            self.db.scalar(
                select(func.count(func.distinct(TreeObservation.tree_id))).where(
                    TreeObservation.tree_id.in_(select(tree_id_query.c.id))
                )
            )
            or 0
        )
        row_total = total + len(trees) - observed_tree_count
        return {
            "tree_id": tree_id,
            "page": target_offset // per_page + 1,
            "row_index": target_offset % per_page,
            "row_total": row_total,
            "tree_count": len(trees),
            "per_page": per_page,
        }

    def plot_map_data(
        self,
        plot_id: str,
        user: User,
        search: str = "",
        species_name: str = "",
        tree_code: str = "",
        survey_date_from: date | None = None,
        survey_date_to: date | None = None,
        sort_by: str = "tree_code",
        sort_order: str = "asc",
    ) -> dict[str, Any]:
        """Return coordinate points and diameter history for a 2D sample-plot map."""
        plot = self._plot(plot_id, user)
        if survey_date_from and survey_date_to and survey_date_from > survey_date_to:
            raise BusinessValidationError("日期范围的开始日期不能晚于结束日期")
        query = select(Tree).where(Tree.plot_id == plot_id, Tree.deleted_at.is_(None))
        cleaned_search, cleaned_species, cleaned_tree = search.strip(), species_name.strip(), tree_code.strip()
        if cleaned_search:
            query = query.where(
                or_(
                    Tree.tree_code.ilike(f"%{cleaned_search}%"),
                    Tree.record_number.ilike(f"%{cleaned_search}%"),
                    Tree.species_name.ilike(f"%{cleaned_search}%"),
                )
            )
        if cleaned_species:
            query = query.where(Tree.species_name == cleaned_species)
        if cleaned_tree:
            query = query.where(Tree.tree_code == cleaned_tree)
        trees = list(self.db.scalars(query))
        reverse = sort_order == "desc"
        if sort_by == "species_name":
            trees.sort(key=lambda item: (str(item.species_name or ""), self._natural_sort_key(item.tree_code)), reverse=reverse)
        elif sort_by == "record_number":
            trees.sort(key=lambda item: (self._natural_sort_key(item.record_number), self._natural_sort_key(item.tree_code)), reverse=reverse)
        else:
            trees.sort(key=lambda item: self._natural_sort_key(item.tree_code), reverse=reverse)
        if not trees:
            return {"plot": model_dict(plot), "points": [], "species": [], "missing_coordinate_trees": 0}
        tree_ids = [tree.id for tree in trees]
        observation_query = select(TreeObservation).where(TreeObservation.tree_id.in_(tree_ids)).order_by(TreeObservation.survey_date.asc())
        if survey_date_from:
            observation_query = observation_query.where(TreeObservation.survey_date >= survey_date_from)
        if survey_date_to:
            observation_query = observation_query.where(TreeObservation.survey_date <= survey_date_to)
        observations = list(self.db.scalars(observation_query))
        grouped: dict[str, list[TreeObservation]] = {}
        for observation in observations:
            grouped.setdefault(observation.tree_id, []).append(observation)
        points: list[dict[str, Any]] = []
        missing_coordinate_trees = 0
        for tree in trees:
            x, y = self._decimal_to_float(tree.position_x), self._decimal_to_float(tree.position_y)
            if x is None or y is None:
                missing_coordinate_trees += 1
                continue
            history = grouped.get(tree.id, [])
            latest = history[-1] if history else None
            pending = self._pending_observation_view(tree) if not history else None
            pending_map = self._map_pending_observation(pending)
            points.append({
                "tree_id": tree.id,
                "record_number": tree.record_number,
                "tree_code": tree.tree_code,
                "species_code": tree.species_code,
                "species_name": tree.species_name,
                "position_x": x,
                "position_y": y,
                "current_status": tree.current_status,
                "observation": self._map_observation(latest) or pending_map,
                "diameter_history": [self._map_observation(item) for item in history] or ([pending_map] if pending_map else []),
            })
        return {
            "plot": model_dict(plot),
            "points": points,
            "species": sorted({item["species_name"] for item in points if item["species_name"]}),
            "missing_coordinate_trees": missing_coordinate_trees,
        }

    @staticmethod
    def _decimal_to_float(value: Decimal | None) -> float | None:
        return float(value) if value is not None else None

    @staticmethod
    def _map_observation(observation: TreeObservation | None) -> dict[str, Any] | None:
        if not observation:
            return None
        crown_width_east_west = DomainService._decimal_to_float(observation.crown_width_east_west)
        crown_width_north_south = DomainService._decimal_to_float(observation.crown_width_north_south)
        crown_width = DomainService._decimal_to_float(observation.crown_width)
        if crown_width is None and crown_width_east_west is not None and crown_width_north_south is not None:
            crown_width = round((crown_width_east_west + crown_width_north_south) / 2, 3)
        extra_data = observation.extra_data if isinstance(observation.extra_data, dict) else {}
        return {
            "id": observation.id,
            "survey_date": observation.survey_date,
            "survey_date_precision": extra_data.get("__survey_date_precision") or "day",
            "diameter_at_breast_height": DomainService._decimal_to_float(observation.diameter_at_breast_height),
            "tree_height": DomainService._decimal_to_float(observation.tree_height),
            "crown_base_height": DomainService._decimal_to_float(observation.crown_base_height),
            "crown_width_east_west": crown_width_east_west,
            "crown_width_north_south": crown_width_north_south,
            "crown_width": crown_width,
            "tree_status": observation.tree_status,
        }

    @staticmethod
    def _map_pending_observation(observation: dict[str, Any] | None) -> dict[str, Any] | None:
        """将无日期导入值转换为二维图使用的观测结构，不丢失原始指标。"""
        if not observation:
            return None
        result = dict(observation)
        for field in (
            "diameter_at_breast_height",
            "tree_height",
            "crown_base_height",
            "crown_width_east_west",
            "crown_width_north_south",
            "crown_width",
            "stand_volume",
        ):
            value = result.get(field)
            try:
                result[field] = float(value) if value not in (None, "") else None
            except (TypeError, ValueError):
                result[field] = None
        result["survey_date"] = result.get("survey_date") or None
        return result

    def create_tree(self, plot_id: str, data: TreeCreate, user: User) -> Tree:
        self._plot(plot_id, user)
        legacy_deleted_tree = self.db.scalar(
            select(Tree).where(
                Tree.plot_id == plot_id,
                Tree.tree_code == data.tree_code,
                Tree.deleted_at.is_not(None),
            )
        )
        if legacy_deleted_tree:
            self._purge_tree_data([legacy_deleted_tree.id])
            self.db.delete(legacy_deleted_tree)
            self.db.flush()
        tree = Tree(plot_id=plot_id, **data.model_dump())
        self.db.add(tree)
        self._commit_conflict("同一样地内单木号不能重复")
        return tree

    def delete_tree(self, tree_id: str, user: User, source_ip: str = "", reason: str = "快速删除录错单木") -> Tree:
        tree = self.get_tree(tree_id, user)
        self._purge_tree_data([tree.id])
        deleted_at = datetime.now(UTC)
        self._audit("trees", tree.id, "deleted_at", None, deleted_at, reason, user, source_ip)
        self.db.delete(tree)
        self.db.commit()
        return tree

    def delete_trees(
        self,
        tree_ids: list[str],
        user: User,
        source_ip: str = "",
        reason: str = "批量删除录错单木",
    ) -> int:
        project_ids = self.repo.accessible_projects_query(user).with_only_columns(Project.id)
        trees = list(
            self.db.scalars(
                select(Tree)
                .join(Plot, Plot.id == Tree.plot_id)
                .where(
                    Tree.id.in_(set(tree_ids)),
                    Tree.deleted_at.is_(None),
                    Plot.deleted_at.is_(None),
                    Plot.project_id.in_(project_ids),
                )
            )
        )
        deleted_at = datetime.now(UTC)
        for tree in trees:
            self._audit("trees", tree.id, "deleted_at", None, deleted_at, reason, user, source_ip)
        self._purge_tree_data([tree.id for tree in trees])
        for tree in trees:
            self.db.delete(tree)
        self.db.commit()
        return len(trees)

    def _purge_tree_data(self, tree_ids: list[str]) -> None:
        """Remove observations and dependent rows before permanently deleting trees."""
        if not tree_ids:
            return
        tree_id_set = set(tree_ids)
        observation_ids = list(
            self.db.scalars(select(TreeObservation.id).where(TreeObservation.tree_id.in_(tree_id_set)))
        )
        issue_filter = [ValidationIssue.tree_id.in_(tree_id_set)]
        if observation_ids:
            observation_id_set = set(observation_ids)
            issue_filter.append(ValidationIssue.observation_id.in_(observation_id_set))
            self.db.query(FormulaCalculation).filter(
                FormulaCalculation.observation_id.in_(observation_id_set)
            ).delete(synchronize_session=False)
            self.db.query(TreeObservation).filter(
                TreeObservation.id.in_(observation_id_set)
            ).delete(synchronize_session=False)
        self.db.query(ValidationIssue).filter(or_(*issue_filter)).delete(synchronize_session=False)

    def get_tree(self, tree_id: str, user: User) -> Tree:
        tree = self.repo.tree(tree_id, user)
        if not tree:
            raise NotFoundError("单木档案")
        return tree

    def update_tree(self, tree_id: str, data: TreeUpdate, user: User, source_ip: str = "") -> Tree:
        tree = self.get_tree(tree_id, user)
        changes = data.model_dump(exclude_unset=True, exclude={"change_reason"})
        for field, value in changes.items():
            old = getattr(tree, field)
            if old != value:
                setattr(tree, field, value)
                self._audit("trees", tree.id, field, old, value, data.change_reason, user, source_ip)
        self._commit_conflict("单木编号与样地内已有档案重复")
        return tree

    def batch_update_tree_numbers(
        self,
        data: TreeBatchNumberRequest,
        user: User,
        source_ip: str = "",
    ) -> dict[str, int]:
        """按台账当前顺序为单木写入连续数字编号。"""
        tree_ids = list(dict.fromkeys(item for item in data.tree_ids if item))
        if tree_ids:
            trees = [self.get_tree(tree_id, user) for tree_id in tree_ids]
            order = {tree_id: index for index, tree_id in enumerate(tree_ids)}
            trees.sort(key=lambda tree: order[tree.id])
        elif data.plot_id:
            self._plot(data.plot_id, user)
            trees = list(
                self.db.scalars(
                    select(Tree).where(Tree.plot_id == data.plot_id, Tree.deleted_at.is_(None))
                )
            )
            trees.sort(key=lambda tree: (self._natural_sort_key(tree.record_number), self._natural_sort_key(tree.tree_code)))
        else:
            raise BusinessValidationError("请先勾选单木，或指定样地后对当前台账设置编号")
        if not trees:
            raise BusinessValidationError("当前没有可设置编号的单木")

        changed = 0
        for index, tree in enumerate(trees):
            new_number = str(data.start_number + index * data.step)
            if tree.record_number != new_number:
                old_number = tree.record_number
                tree.record_number = new_number
                self._audit("trees", tree.id, "record_number", old_number, new_number, data.change_reason, user, source_ip)
                changed += 1
        self.db.commit()
        return {"updated": changed, "total": len(trees), "start_number": data.start_number, "step": data.step}

    def history(self, tree_id: str, user: User) -> list[TreeObservation]:
        self.get_tree(tree_id, user)
        return list(self.db.scalars(select(TreeObservation).where(TreeObservation.tree_id == tree_id).order_by(TreeObservation.survey_date.desc())))

    def history_view(self, tree_id: str, user: User) -> list[dict[str, Any]]:
        """Return historical observations with current logical quality findings for display."""
        tree = self.get_tree(tree_id, user)
        plot = self._plot(tree.plot_id, user)
        observations = list(
            self.db.scalars(
                select(TreeObservation)
                .where(TreeObservation.tree_id == tree_id)
                .order_by(TreeObservation.survey_date.asc())
            )
        )
        previous: dict[str, Any] = {}
        rules = [model_dict(rule) for rule in self.repo.enabled_rules()]
        context = self._plot_context(plot)
        result: list[dict[str, Any]] = []
        for observation in observations:
            view = self._observation_view_data(observation)
            record = {**view, "tree_code": tree.tree_code, "species_name": tree.species_name}
            findings = self.engine.validate_record(record, previous or None, context, rules)
            view["validation_findings"] = [
                item.to_dict() for item in findings if item.severity != "INFO"
            ]
            result.append(view)
            previous = record
        return list(reversed(result))

    def create_observation(self, tree_id: str, data: ObservationInput, user: User) -> tuple[TreeObservation, list[dict[str, Any]]]:
        tree = self.get_tree(tree_id, user)
        plot = self._plot(tree.plot_id, user)
        if data.crown_width is None:
            data = data.model_copy(
                update={"crown_width": self._calculated_crown_width(data.crown_width_east_west, data.crown_width_north_south)}
            )
        previous = self.repo.previous_observation(tree.id, data.survey_date)
        record = {**data.model_dump(), "tree_code": tree.tree_code, "species_name": tree.species_name}
        findings = self.engine.validate_record(
            record,
            self._observation_context(previous, tree) if previous else None,
            self._plot_context(plot),
            [model_dict(rule) for rule in self.repo.enabled_rules()],
        )
        status = self._status_from_findings(findings)
        observation = TreeObservation(
            tree_id=tree.id,
            surveyor_id=user.id,
            review_status=status,
            **data.model_dump(),
        )
        self.db.add(observation)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("同一单木同一天不能重复观测") from exc
        self._replace_issues(observation, tree, plot, findings)
        self.db.commit()
        self.db.refresh(observation)
        return observation, [item.to_dict() for item in findings]

    def update_observation(self, observation_id: str, data: ObservationInput, user: User, change_reason: str, source_ip: str = "") -> tuple[TreeObservation, list[dict[str, Any]]]:
        observation = self.repo.observation(observation_id, user)
        if not observation:
            raise NotFoundError("观测记录")
        tree = self.get_tree(observation.tree_id, user)
        plot = self._plot(tree.plot_id, user)
        if data.crown_width is None:
            data = data.model_copy(
                update={"crown_width": self._calculated_crown_width(data.crown_width_east_west, data.crown_width_north_south)}
            )
        previous = self.repo.previous_observation(tree.id, data.survey_date, observation.id)
        for field, value in data.model_dump().items():
            old = getattr(observation, field)
            if old != value:
                setattr(observation, field, value)
                self._audit("tree_observations", observation.id, field, old, value, change_reason, user, source_ip)
        record = {**data.model_dump(), "tree_code": tree.tree_code, "species_name": tree.species_name}
        findings = self.engine.validate_record(
            record,
            self._observation_context(previous, tree) if previous else None,
            self._plot_context(plot),
            [model_dict(rule) for rule in self.repo.enabled_rules()],
        )
        observation.review_status = self._status_from_findings(findings)
        self._replace_issues(observation, tree, plot, findings)
        self._commit_conflict("同一单木同一天不能重复观测")
        return observation, [item.to_dict() for item in findings]

    @staticmethod
    def _decimal_or_none(value: Any) -> Decimal | None:
        if value in (None, ""):
            return None
        try:
            return Decimal(str(value).strip())
        except (ArithmeticError, ValueError):
            return None

    def batch_update_observation_date(
        self,
        data: ObservationBatchDateRequest,
        user: User,
        source_ip: str = "",
    ) -> dict[str, int]:
        """一次性设置台账勾选行的调查日期。

        有正式观测记录的行只更新日期；没有日期的导入行仍保存在 Tree.extra_data，
        这里将其转成正式观测，保留原始测量值，不伪造胸径、树高等字段。
        """
        observation_ids = list(dict.fromkeys(item for item in data.observation_ids if item))
        pending_tree_ids = list(dict.fromkeys(item for item in data.pending_tree_ids if item))
        if not observation_ids and not pending_tree_ids:
            raise BusinessValidationError("请至少勾选一条台账记录")

        formal: list[tuple[TreeObservation, Tree]] = []
        for observation_id in observation_ids:
            observation = self.repo.observation(observation_id, user)
            if not observation:
                raise NotFoundError("观测记录")
            tree = self.get_tree(observation.tree_id, user)
            duplicate = self.db.scalar(
                select(TreeObservation).where(
                    TreeObservation.tree_id == tree.id,
                    TreeObservation.survey_date == data.survey_date,
                    TreeObservation.id != observation.id,
                )
            )
            if duplicate:
                raise BusinessValidationError(
                    f"单木号 {tree.tree_code} 已存在 {data.survey_date.isoformat()} 观测，未修改任何日期"
                )
            formal.append((observation, tree))

        pending: list[tuple[Tree, dict[str, Any]]] = []
        skipped = 0
        for tree_id in pending_tree_ids:
            tree = self.get_tree(tree_id, user)
            view = self._pending_observation_view(tree)
            if not view:
                # 允许只有坐标、编号或状态而没有测量值的导入行先落日期，
                # 胸径/树高等字段保持为空，后续仍可在台账补录。
                view = {
                    "id": "",
                    "tree_status": tree.current_status or "活立木",
                    "review_status": "draft",
                    "extra_data": {},
                }
            duplicate = self.db.scalar(
                select(TreeObservation).where(
                    TreeObservation.tree_id == tree.id,
                    TreeObservation.survey_date == data.survey_date,
                )
            )
            if duplicate:
                raise BusinessValidationError(
                    f"单木号 {tree.tree_code} 已存在 {data.survey_date.isoformat()} 观测，未修改任何日期"
                )
            pending.append((tree, view))

        updated = 0
        for observation, _tree in formal:
            old_date = observation.survey_date
            if not _tree.current_status:
                _tree.current_status = "活立木"
            if old_date != data.survey_date:
                observation.survey_date = data.survey_date
                self._audit(
                    "tree_observations",
                    observation.id,
                    "survey_date",
                    old_date,
                    data.survey_date,
                    data.change_reason,
                    user,
                    source_ip,
                )
                updated += 1

        created = 0
        for tree, view in pending:
            east_west = self._decimal_or_none(view.get("crown_width_east_west"))
            north_south = self._decimal_or_none(view.get("crown_width_north_south"))
            crown_width = self._decimal_or_none(view.get("crown_width"))
            if crown_width is None:
                crown_width = self._calculated_crown_width(east_west, north_south)
            previous = self.repo.previous_observation(tree.id, data.survey_date)
            record = {
                "survey_date": data.survey_date,
                "diameter_at_breast_height": self._decimal_or_none(view.get("diameter_at_breast_height")),
                "tree_height": self._decimal_or_none(view.get("tree_height")),
                "crown_base_height": self._decimal_or_none(view.get("crown_base_height")),
                "crown_width_east_west": east_west,
                "crown_width_north_south": north_south,
                "crown_width": crown_width,
                "stand_volume": self._decimal_or_none(view.get("stand_volume")),
                "tree_age": view.get("tree_age"),
                "health_status": str(view.get("health_status") or "健康"),
                "tree_status": str(view.get("tree_status") or tree.current_status or "活立木"),
                "harvest_status": str(view.get("harvest_status") or ""),
                "disaster_type": str(view.get("disaster_type") or ""),
                "disaster_degree": str(view.get("disaster_degree") or ""),
                "disaster_part": str(view.get("disaster_part") or ""),
                "measurement_method": "导入数据",
                "source_type": "import",
                "tree_code": tree.tree_code,
                "species_name": tree.species_name,
            }
            findings = self.engine.validate_record(
                record,
                self._observation_context(previous, tree) if previous else None,
                self._plot_context(self._plot(tree.plot_id, user)),
                [model_dict(rule) for rule in self.repo.enabled_rules()],
            )
            observation = TreeObservation(
                tree_id=tree.id,
                survey_date=data.survey_date,
                diameter_at_breast_height=record["diameter_at_breast_height"],
                tree_height=record["tree_height"],
                crown_base_height=record["crown_base_height"],
                crown_width_east_west=east_west,
                crown_width_north_south=north_south,
                crown_width=crown_width,
                stand_volume=record["stand_volume"],
                tree_age=record["tree_age"],
                health_status=record["health_status"],
                tree_status=record["tree_status"],
                harvest_status=record["harvest_status"],
                disaster_type=record["disaster_type"],
                disaster_degree=record["disaster_degree"],
                disaster_part=record["disaster_part"],
                measurement_method=record["measurement_method"],
                source_type=record["source_type"],
                surveyor_id=user.id,
                review_status=self._status_from_findings(findings),
            )
            self.db.add(observation)
            self.db.flush()
            if not tree.current_status:
                tree.current_status = observation.tree_status or "活立木"
            self._replace_issues(observation, tree, self._plot(tree.plot_id, user), findings)
            extras = dict(tree.extra_data) if isinstance(tree.extra_data, dict) else {}
            for key in list(extras):
                if key in {
                    "survey_date", "diameter_at_breast_height", "tree_height", "crown_base_height",
                    "crown_width_east_west", "crown_width_north_south", "crown_width", "stand_volume",
                    "tree_age", "health_status", "tree_status", "harvest_status", "disaster_type",
                    "disaster_degree", "disaster_part", "notes",
                } or str(key).startswith("待补录"):
                    extras.pop(key, None)
            tree.extra_data = extras
            self._audit("trees", tree.id, "extra_data", "导入暂存观测", data.survey_date, data.change_reason, user, source_ip)
            created += 1

        self._commit_conflict("同一单木同一天不能重复观测")
        return {"updated": updated, "created": created, "skipped": skipped}

    def submit_observation(self, observation_id: str, user: User) -> TreeObservation:
        observation = self.repo.observation(observation_id, user)
        if not observation:
            raise NotFoundError("观测记录")
        pending = list(self.db.scalars(select(ValidationIssue).where(ValidationIssue.observation_id == observation.id, ValidationIssue.status == "pending")))
        errors = [issue for issue in pending if issue.severity == "ERROR"]
        high_risk = [issue for issue in pending if issue.severity == "HIGH_RISK"]
        if errors:
            raise BusinessValidationError("仍有阻断错误，不能提交审核", [{"field": item.field_name, "message": item.issue_message} for item in errors])
        if high_risk and not observation.anomaly_reason.strip():
            raise BusinessValidationError("高风险异常必须选择或填写保留原因")
        observation.review_status = "pending_review"
        self._audit("tree_observations", observation.id, "review_status", "draft", "pending_review", "提交审核", user)
        self.db.commit()
        return observation

    def review_observation(self, observation_id: str, data: ReviewRequest, user: User) -> TreeObservation:
        if user.role.code not in {"reviewer", "expert", "project_manager", "admin"}:
            raise PermissionDeniedError("仅审核人员、林业专家、项目负责人或管理员可审核记录")
        observation = self.repo.observation(observation_id, user)
        if not observation:
            raise NotFoundError("观测记录")
        old = observation.review_status
        observation.review_status = "approved" if data.action == "approve" else "rejected"
        self._audit("tree_observations", observation.id, "review_status", old, observation.review_status, data.reason or data.action, user)
        self.db.commit()
        return observation

    def validate_for_tree(self, tree_id: str, record: dict[str, Any], user: User) -> list[dict[str, Any]]:
        tree = self.get_tree(tree_id, user)
        plot = self._plot(tree.plot_id, user)
        survey_date = self.engine._date(record.get("survey_date"))
        previous = self.repo.previous_observation(tree.id, survey_date) if survey_date else None
        complete = {**record, "tree_code": tree.tree_code, "species_name": record.get("species_name", tree.species_name)}
        return [
            item.to_dict()
            for item in self.engine.validate_record(
                complete,
                self._observation_context(previous, tree) if previous else None,
                self._plot_context(plot),
                [model_dict(rule) for rule in self.repo.enabled_rules()],
            )
        ]

    def _plot(self, plot_id: str, user: User) -> Plot:
        plot = self.repo.plot(plot_id, user)
        if not plot:
            raise NotFoundError("样地")
        return plot

    def _plot_context(self, plot: Plot) -> dict[str, Any]:
        settings = get_settings()
        median = self.db.scalar(
            select(func.avg(TreeObservation.diameter_at_breast_height))
            .join(Tree, Tree.id == TreeObservation.tree_id)
            .where(Tree.plot_id == plot.id)
        )
        return {
            "province": self.db.scalar(select(Project.province).where(Project.id == plot.project_id)),
            "forest_origin": plot.forest_origin,
            "plot_median_dbh": median,
            "dbh_annual_growth_limit": settings.dbh_annual_growth_limit,
            "height_annual_growth_limit": settings.height_annual_growth_limit,
        }

    @staticmethod
    def _observation_context(observation: TreeObservation | None, tree: Tree) -> dict[str, Any]:
        if not observation:
            return {}
        return {**model_dict(observation), "species_name": tree.species_name}

    @staticmethod
    def _status_from_findings(findings: list[Any]) -> str:
        if any(item.severity == "ERROR" for item in findings):
            return "validation_failed"
        if any(item.severity == "HIGH_RISK" for item in findings):
            return "pending_confirmation"
        return "draft"

    def _replace_issues(self, observation: TreeObservation, tree: Tree, plot: Plot, findings: list[Any]) -> None:
        self.db.query(ValidationIssue).filter(
            ValidationIssue.observation_id == observation.id, ValidationIssue.status == "pending"
        ).delete(synchronize_session=False)
        for finding in findings:
            if finding.severity == "INFO":
                continue
            self.db.add(
                ValidationIssue(
                    project_id=plot.project_id,
                    plot_id=plot.id,
                    tree_id=tree.id,
                    observation_id=observation.id,
                    field_name=finding.field_name,
                    current_value=str(finding.current_value) if finding.current_value is not None else None,
                    historical_value=str(finding.historical_value) if finding.historical_value is not None else None,
                    severity=finding.severity,
                    issue_message=finding.message,
                    suggestion=finding.suggestion,
                    suggested_value=str(finding.suggested_value) if finding.suggested_value is not None else None,
                )
            )

    def _audit(self, table: str, record_id: str, field: str, old: Any, new: Any, reason: str, user: User, source_ip: str = "") -> None:
        self.db.add(
            DataChangeLog(
                table_name=table,
                record_id=record_id,
                field_name=field,
                old_value=str(old) if old is not None else None,
                new_value=str(new) if new is not None else None,
                change_reason=reason,
                changed_by=user.id,
                source_ip=source_ip,
            )
        )

    def _commit_conflict(self, detail: str) -> None:
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(detail) from exc
