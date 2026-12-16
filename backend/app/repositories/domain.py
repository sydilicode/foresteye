from datetime import date
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.models.models import (
    ImportBatch,
    Plot,
    Project,
    ProjectMember,
    Tree,
    TreeObservation,
    User,
    ValidationIssue,
    ValidationRule,
)

ELEVATED_ROLES = {"admin", "reviewer", "expert", "project_manager", "data_entry", "tutor"}


class DomainRepository:
    def __init__(self, db: Session):
        self.db = db

    def accessible_projects_query(self, user: User) -> Select[tuple[Project]]:
        query = select(Project).where(Project.deleted_at.is_(None))
        if user.role.code not in ELEVATED_ROLES:
            member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
            query = query.where(or_(Project.owner_id == user.id, Project.id.in_(member_ids)))
        return query

    def project(self, project_id: str, user: User) -> Project | None:
        return self.db.scalar(self.accessible_projects_query(user).where(Project.id == project_id))

    def plot(self, plot_id: str, user: User) -> Plot | None:
        return self.db.scalar(
            select(Plot)
            .join(Project, Project.id == Plot.project_id)
            .where(Plot.id == plot_id, Plot.deleted_at.is_(None), Project.id.in_(self.accessible_projects_query(user).with_only_columns(Project.id)))
        )

    def tree(self, tree_id: str, user: User) -> Tree | None:
        return self.db.scalar(
            select(Tree)
            .join(Plot, Plot.id == Tree.plot_id)
            .join(Project, Project.id == Plot.project_id)
            .where(Tree.id == tree_id, Tree.deleted_at.is_(None), Plot.deleted_at.is_(None), Project.id.in_(self.accessible_projects_query(user).with_only_columns(Project.id)))
        )

    def observation(self, observation_id: str, user: User) -> TreeObservation | None:
        return self.db.scalar(
            select(TreeObservation)
            .join(Tree, Tree.id == TreeObservation.tree_id)
            .join(Plot, Plot.id == Tree.plot_id)
            .join(Project, Project.id == Plot.project_id)
            .where(TreeObservation.id == observation_id, Plot.deleted_at.is_(None), Project.id.in_(self.accessible_projects_query(user).with_only_columns(Project.id)))
        )

    def previous_observation(self, tree_id: str, survey_date: date, exclude_id: str | None = None) -> TreeObservation | None:
        query = select(TreeObservation).where(
            TreeObservation.tree_id == tree_id, TreeObservation.survey_date < survey_date
        )
        if exclude_id:
            query = query.where(TreeObservation.id != exclude_id)
        return self.db.scalar(query.order_by(TreeObservation.survey_date.desc()).limit(1))

    def enabled_rules(self) -> list[ValidationRule]:
        return list(
            self.db.scalars(
                select(ValidationRule).where(ValidationRule.enabled.is_(True)).order_by(ValidationRule.priority)
            )
        )

    def batch(self, batch_id: str, user: User) -> ImportBatch | None:
        return self.db.scalar(
            select(ImportBatch).where(
                ImportBatch.id == batch_id,
                ImportBatch.project_id.in_(self.accessible_projects_query(user).with_only_columns(Project.id)),
            )
        )

    def dashboard(self, user: User) -> dict[str, Any]:
        projects = self.accessible_projects_query(user).with_only_columns(Project.id).subquery()
        project_ids = select(projects.c.id)
        plot_ids = select(Plot.id).where(Plot.project_id.in_(project_ids), Plot.deleted_at.is_(None))
        tree_ids = select(Tree.id).where(Tree.plot_id.in_(plot_ids), Tree.deleted_at.is_(None))
        current_month = date.today().replace(day=1)
        issue_base = ValidationIssue.project_id.in_(project_ids)
        total_observations = self.db.scalar(select(func.count()).select_from(TreeObservation).where(TreeObservation.tree_id.in_(tree_ids))) or 0
        approved = self.db.scalar(
            select(func.count()).select_from(TreeObservation).where(
                TreeObservation.tree_id.in_(tree_ids), TreeObservation.review_status == "approved"
            )
        ) or 0
        severity_rows = self.db.execute(
            select(ValidationIssue.severity, func.count())
            .where(issue_base, ValidationIssue.status == "pending")
            .group_by(ValidationIssue.severity)
        ).all()
        return {
            "project_count": self.db.scalar(select(func.count()).select_from(projects)) or 0,
            "plot_count": self.db.scalar(select(func.count()).select_from(Plot).where(Plot.id.in_(plot_ids))) or 0,
            "tree_count": self.db.scalar(select(func.count()).select_from(Tree).where(Tree.id.in_(tree_ids))) or 0,
            "observation_count": total_observations,
            "pending_error_count": self.db.scalar(
                select(func.count()).select_from(ValidationIssue).where(issue_base, ValidationIssue.status == "pending", ValidationIssue.severity == "ERROR")
            ) or 0,
            "pending_high_risk_count": self.db.scalar(
                select(func.count()).select_from(ValidationIssue).where(issue_base, ValidationIssue.status == "pending", ValidationIssue.severity == "HIGH_RISK")
            ) or 0,
            "pending_review_count": self.db.scalar(
                select(func.count()).select_from(TreeObservation).where(TreeObservation.tree_id.in_(tree_ids), TreeObservation.review_status == "pending_review")
            ) or 0,
            "month_entry_count": self.db.scalar(
                select(func.count()).select_from(TreeObservation).where(TreeObservation.tree_id.in_(tree_ids), TreeObservation.created_at >= current_month)
            ) or 0,
            "pass_rate": round(approved / total_observations * 100, 1) if total_observations else 100.0,
            "issue_ranking": [{"severity": row[0], "count": row[1]} for row in severity_rows],
            "recent_imports": [
                {"id": item.id, "status": item.status, "total_rows": item.total_rows, "created_at": item.created_at}
                for item in self.db.scalars(
                    select(ImportBatch).where(ImportBatch.project_id.in_(project_ids)).order_by(ImportBatch.created_at.desc()).limit(5)
                )
            ],
        }
