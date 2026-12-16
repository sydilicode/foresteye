"""导师/学生演示账号的种子测试。"""

from app.seed import seed


def test_seed_creates_tutor_and_student_accounts(db, client):
    seed()

    tutor_login = client.post("/api/auth/login", json={"username": "tutor", "password": "Forestry@2026"})
    assert tutor_login.status_code == 200
    assert tutor_login.json()["data"]["user"]["role_name"] == "导师"

    student_login = client.post("/api/auth/login", json={"username": "student", "password": "Forestry@2026"})
    assert student_login.status_code == 200
    assert student_login.json()["data"]["user"]["role_name"] == "学生"

    student_headers = {"Authorization": f"Bearer {student_login.json()['data']['access_token']}"}
    projects = client.get("/api/projects", headers=student_headers).json()["data"]
    # 学生以成员身份可以看到两个虚构演示项目，但只限自己参与的项目
    assert any(item["project_code"] == "DEMO-2025" for item in projects)
    assert any(item["project_code"] == "DEMO-2026" for item in projects)

    tutor_headers = {"Authorization": f"Bearer {tutor_login.json()['data']['access_token']}"}
    audit = client.get("/api/audit-logs", headers=tutor_headers)
    assert audit.status_code == 200
