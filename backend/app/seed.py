"""初始化演示数据。

所有单位、项目、地名、人员与坐标均为虚构的示例数据，仅用于本地演示与测试，
不代表任何真实机构、真实样地或真实调查成果。
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.models import (
    Plot,
    Project,
    ProjectMember,
    Role,
    SpeciesDictionary,
    Tree,
    TreeObservation,
    User,
    ValidationRule,
)

ROLES = {
    "investigator": "调查人员",
    "data_entry": "数据录入人员",
    "reviewer": "审核人员",
    "expert": "林业专家",
    "project_manager": "项目负责人",
    "tutor": "导师",
    "student": "学生",
    "admin": "系统管理员",
}

DEFAULT_DEMO_PASSWORD = "Forestry@2026"


def seed() -> None:
    demo_password = get_settings().demo_password or DEFAULT_DEMO_PASSWORD
    with SessionLocal() as db:
        role_models: dict[str, Role] = {}
        for code, name in ROLES.items():
            role = db.scalar(select(Role).where(Role.code == code))
            if not role:
                role = Role(code=code, name=name)
                db.add(role)
                db.flush()
            role_models[code] = role

        users = {
            "admin": ("演示管理员", "admin"),
            "surveyor": ("演示调查员", "investigator"),
            "reviewer": ("演示审核员", "reviewer"),
            "expert": ("演示专家", "expert"),
            "tutor": ("演示导师", "tutor"),
            "student": ("演示学生", "student"),
        }
        user_models: dict[str, User] = {}
        for username, (real_name, role_code) in users.items():
            user = db.scalar(select(User).where(User.username == username))
            if not user:
                user = User(
                    username=username,
                    password_hash=hash_password(demo_password),
                    real_name=real_name,
                    role_id=role_models[role_code].id,
                    organization="示例林业调查中心",
                )
                db.add(user)
                db.flush()
            user_models[username] = user

        # 演示项目一：云岭林区人工样地复查（虚构）
        project = db.scalar(select(Project).where(Project.project_code == "DEMO-2025"))
        if not project:
            project = Project(
                project_code="DEMO-2025",
                project_name="云岭林区人工样地复查",
                organization="示例林业调查中心",
                province="示例省",
                city="云岭市",
                county="青岚县",
                start_date=date(2025, 6, 1),
                end_date=date(2025, 10, 31),
                owner_id=user_models["admin"].id,
            )
            db.add(project)
            db.flush()
            for user in user_models.values():
                db.add(ProjectMember(project_id=project.id, user_id=user.id, responsibility="data_entry"))
        else:
            for username in ("tutor", "student"):
                user = user_models.get(username)
                if user and not db.scalar(
                    select(ProjectMember).where(ProjectMember.project_id == project.id, ProjectMember.user_id == user.id)
                ):
                    db.add(ProjectMember(project_id=project.id, user_id=user.id, responsibility="data_entry"))

        # 演示项目二：溪畔绿地无人机巡查（虚构，导师名下，便于演练导师/学生视角）
        demo_b = db.scalar(select(Project).where(Project.project_code == "DEMO-2026"))
        if not demo_b:
            demo_b = Project(
                project_code="DEMO-2026",
                project_name="溪畔绿地无人机巡查",
                organization="示例园林绿化管理中心",
                province="示例省",
                city="溪畔市",
                county="溪南区",
                start_date=date(2026, 4, 1),
                end_date=date(2026, 11, 30),
                owner_id=user_models["tutor"].id,
            )
            db.add(demo_b)
            db.flush()
            for username in ("tutor", "student", "admin"):
                db.add(ProjectMember(project_id=demo_b.id, user_id=user_models[username].id, responsibility="data_entry"))
        db.flush()

        plot = db.scalar(select(Plot).where(Plot.project_id == project.id, Plot.plot_code == "YL-01"))
        if not plot:
            plot = Plot(
                project_id=project.id,
                plot_code="YL-01",
                forest_farm="云岭示范林场",
                compartment="3",
                subcompartment="1-2",
                longitude=Decimal("110.5123"),
                latitude=Decimal("30.2086"),
                altitude=Decimal("820"),
                plot_area=Decimal("600"),
                forest_origin="人工林",
                dominant_species="杉木",
                stand_age=28,
                canopy_density=Decimal("0.75"),
                survey_date=date(2025, 7, 15),
            )
            db.add(plot)
            db.flush()

        demo_b_plot = db.scalar(select(Plot).where(Plot.project_id == demo_b.id, Plot.plot_code == "XP-01"))
        if not demo_b_plot:
            demo_b_plot = Plot(
                project_id=demo_b.id,
                plot_code="XP-01",
                forest_farm="溪畔公园东区绿地",
                compartment="2",
                subcompartment="1-1",
                longitude=Decimal("110.5480"),
                latitude=Decimal("30.2310"),
                altitude=Decimal("760"),
                plot_area=Decimal("800"),
                forest_origin="人工林",
                dominant_species="香樟",
                stand_age=15,
                canopy_density=Decimal("0.60"),
                survey_date=date(2026, 5, 20),
            )
            db.add(demo_b_plot)
            db.flush()

        species_data = [
            ("CLF", "杉木", "Cunninghamia lanceolata", ["杉"]),
            ("CCO", "香樟", "Cinnamomum camphora", ["樟树"]),
            ("PMA", "马尾松", "Pinus massoniana", ["松树", "马尾松树"]),
            ("QAC", "青冈", "Quercus glauca", ["青冈栎"]),
        ]
        for code, name, scientific, aliases in species_data:
            if not db.scalar(select(SpeciesDictionary).where(SpeciesDictionary.species_code == code)):
                db.add(SpeciesDictionary(species_code=code, standard_name=name, scientific_name=scientific, aliases=aliases))

        tree = db.scalar(select(Tree).where(Tree.plot_id == plot.id, Tree.tree_code == "T-001"))
        if not tree:
            tree = Tree(
                plot_id=plot.id,
                tree_code="T-001",
                species_code="CLF",
                species_name="杉木",
                tag_code="YL01-001",
                first_survey_date=date(2025, 6, 12),
            )
            db.add(tree)
            db.flush()
            db.add(
                TreeObservation(
                    tree_id=tree.id,
                    survey_date=date(2025, 6, 12),
                    diameter_at_breast_height=Decimal("18.6"),
                    tree_height=Decimal("13.2"),
                    crown_width_east_west=Decimal("3.6"),
                    crown_width_north_south=Decimal("3.4"),
                    crown_base_height=Decimal("5.2"),
                    surveyor_id=user_models["surveyor"].id,
                    review_status="approved",
                )
            )

        rules = [
            (
                "DBH_MAX_DEMO",
                "胸径常见范围提醒",
                "diameter_at_breast_height",
                {"all": [{"field": "diameter_at_breast_height", "operator": "greater_than", "value": 300}]},
                "WARNING",
                "胸径超过当前演示规则的常见上限 300 cm，请核对单位。",
            ),
            (
                "HEIGHT_MAX_DEMO",
                "树高常见范围提醒",
                "tree_height",
                {"all": [{"field": "tree_height", "operator": "greater_than", "value": 80}]},
                "WARNING",
                "树高超过当前演示规则的常见上限 80 m，请核对单位。",
            ),
        ]
        for code, name, field, expression, severity, message in rules:
            if not db.scalar(select(ValidationRule).where(ValidationRule.rule_code == code)):
                db.add(
                    ValidationRule(
                        rule_code=code,
                        rule_name=name,
                        category="范围检查",
                        target_field=field,
                        condition_expression=expression,
                        severity=severity,
                        message_template=message,
                        suggestion_template="查看原始记录并确认单位",
                        created_by=user_models["expert"].id,
                    )
                )
        db.commit()
        print(
            "演示数据初始化完成（全部为虚构示例）。账号：admin / tutor / student / surveyor / reviewer / expert，"
            f"密码均为 {demo_password}（可通过 FORESTRY_DEMO_PASSWORD 覆盖）"
        )


if __name__ == "__main__":
    seed()
