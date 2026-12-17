"""登出后刷新令牌应在服务端被吊销。"""


def test_logout_revokes_refresh_token(client):
    login = client.post("/api/auth/login", json={"username": "admin", "password": "Forestry@2026"})
    assert login.status_code == 200
    refresh_token = client.cookies.get("forestry_refresh_token")
    assert refresh_token

    assert client.post("/api/auth/refresh").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert not client.cookies.get("forestry_refresh_token")

    # 即便有人保留了旧的刷新令牌，登出后也不能再换取访问令牌
    reused = client.post("/api/auth/refresh", cookies={"forestry_refresh_token": refresh_token})
    assert reused.status_code == 401
    assert reused.json()["type"] == "UNAUTHORIZED"
