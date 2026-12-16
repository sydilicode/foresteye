import os
from datetime import date
from pathlib import Path

os.environ["FORESTRY_DATABASE_URL"] = "sqlite+pysqlite:///./data/test_forestry.db"
os.environ["FORESTRY_SECRET_KEY"] = "test-secret-key-that-is-longer-than-thirty-two-characters"
os.environ["FORESTRY_UPLOAD_DIR"] = "./data/test_uploads"

import pytest
from fastapi.testclient import TestClient

from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.main import app, rate_windows
from app.models.models import Plot, Project, ProjectMember, Role, Tree, TreeObservation, User


@pytest.fixture(autouse=True)
def reset_database():
    Path("data").mkdir(parents=True, exist_ok=True)
    rate_windows.clear()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Path("data/test_uploads").mkdir(parents=True, exist_ok=True)
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def seeded(db):
    admin_role = Role(code="admin", name="系统管理员")
    investigator_role = Role(code="investigator", name="调查人员")
    reviewer_role = Role(code="reviewer", name="审核人员")
    db.add_all([admin_role, investigator_role, reviewer_role])
    db.flush()
    admin = User(
        username="admin",
        password_hash=hash_password("Forestry@2026"),
        real_name="测试管理员",
        role_id=admin_role.id,
        organization="测试中心",
    )
    reviewer = User(
        username="reviewer",
        password_hash=hash_password("Forestry@2026"),
        real_name="测试审核员",
        role_id=reviewer_role.id,
        organization="测试中心",
    )
    db.add_all([admin, reviewer])
    db.flush()
    project = Project(project_code="TEST-001", project_name="测试项目", owner_id=admin.id, province="浙江省")
    db.add(project)
    db.flush()
    db.add_all(
        [
            ProjectMember(project_id=project.id, user_id=admin.id, responsibility="owner"),
            ProjectMember(project_id=project.id, user_id=reviewer.id, responsibility="reviewer"),
        ]
    )
    plot = Plot(project_id=project.id, plot_code="P-01", forest_farm="测试林场", forest_origin="天然林")
    db.add(plot)
    db.flush()
    tree = Tree(
        plot_id=plot.id,
        tree_code="T-001",
        species_name="马尾松",
        species_code="PMA",
        first_survey_date=date(2025, 6, 12),
    )
    db.add(tree)
    db.flush()
    history = TreeObservation(
        tree_id=tree.id,
        survey_date=date(2025, 6, 12),
        diameter_at_breast_height=20.5,
        tree_height=12.4,
        crown_base_height=5.6,
        surveyor_id=admin.id,
        review_status="approved",
    )
    db.add(history)
    db.commit()
    return {"admin": admin, "reviewer": reviewer, "project": project, "plot": plot, "tree": tree, "history": history}


@pytest.fixture
def client(seeded):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "Forestry@2026"})
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}
