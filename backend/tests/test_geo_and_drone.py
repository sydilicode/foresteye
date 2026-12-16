from app.core.security import hash_password
from app.models.models import GeoFile, Project, ProjectMember, Role, User


def _fake_tif() -> bytes:
    return b"II*\x00" + b"\x00" * 512


def _fake_zip() -> bytes:
    return b"PK\x03\x04" + b"\x00" * 400


def test_geo_file_upload_download_and_delete(client, auth_headers, seeded):
    project_id = seeded["project"].id
    created = client.post(
        "/api/geo-files",
        data={"project_id": project_id, "note": "演示影像"},
        files={"file": ("demo_ortho.tif", _fake_tif(), "image/tiff")},
        headers=auth_headers,
    )
    assert created.status_code == 201
    geo = created.json()["data"]
    assert geo["kind"] == "raster"
    assert geo["original_filename"] == "demo_ortho.tif"
    assert geo["note"] == "演示影像"

    listing = client.get(f"/api/geo-files?project_id={project_id}", headers=auth_headers)
    assert listing.status_code == 200
    assert any(item["id"] == geo["id"] for item in listing.json()["data"])

    download = client.get(f"/api/geo-files/{geo['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.content.startswith(b"II*\x00")
    assert download.headers["X-Geo-Kind"] == "raster"

    deleted = client.delete(f"/api/geo-files/{geo['id']}", headers=auth_headers)
    assert deleted.status_code == 200
    after = client.get(f"/api/geo-files?project_id={project_id}", headers=auth_headers)
    assert all(item["id"] != geo["id"] for item in after.json()["data"])


def test_geo_file_shapefile_zip_and_validation(client, auth_headers, seeded):
    project_id = seeded["project"].id
    vector = client.post(
        "/api/geo-files",
        data={"project_id": project_id},
        files={"file": ("boundary.zip", _fake_zip(), "application/zip")},
        headers=auth_headers,
    )
    assert vector.status_code == 201
    assert vector.json()["data"]["kind"] == "vector"

    bad_suffix = client.post(
        "/api/geo-files",
        data={"project_id": project_id},
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=auth_headers,
    )
    assert bad_suffix.status_code == 422

    fake_tif = client.post(
        "/api/geo-files",
        data={"project_id": project_id},
        files={"file": ("fake.tif", b"not-a-tiff", "image/tiff")},
        headers=auth_headers,
    )
    assert fake_tif.status_code == 422

    empty_zip = client.post(
        "/api/geo-files",
        data={"project_id": project_id},
        files={"file": ("empty.zip", b"PK\x03\x04", "application/zip")},
        headers=auth_headers,
    )
    assert empty_zip.status_code == 422

    unknown_project = client.post(
        "/api/geo-files",
        data={"project_id": "00000000-0000-0000-0000-000000000000"},
        files={"file": ("demo_ortho.tif", _fake_tif(), "image/tiff")},
        headers=auth_headers,
    )
    assert unknown_project.status_code == 404


def test_geo_file_download_missing_stored_file(client, auth_headers, seeded, db):
    geo = GeoFile(
        project_id=seeded["project"].id,
        original_filename="lost.tif",
        stored_filename="missing.tif",
        kind="raster",
        file_size=10,
        uploaded_by=seeded["admin"].id,
    )
    db.add(geo)
    db.commit()
    response = client.get(f"/api/geo-files/{geo.id}/download", headers=auth_headers)
    assert response.status_code == 404


def test_drone_flight_crud_flow(client, auth_headers, seeded):
    project_id = seeded["project"].id
    created = client.post(
        "/api/drone-flights",
        json={
            "project_id": project_id,
            "plot_id": seeded["plot"].id,
            "flight_code": "LM001-2026-0901-01",
            "flight_date": "2026-09-01",
            "drone_model": "DJI M350 RTK",
            "sensor_type": "烟感",
            "pilot": "演示调查员",
            "weather": "晴，微风 2 级",
            "takeoff_time": "09:30",
            "landing_time": "10:05",
            "duration_minutes": 35,
            "altitude_m": 120,
            "speed_ms": 8.5,
            "gsd_cm": 3.5,
            "forward_overlap_pct": 80,
            "side_overlap_pct": 70,
            "area_ha": 42.5,
            "image_count": 318,
            "route_point_count": 12,
            "takeoff_longitude": 108.75,
            "takeoff_latitude": 34.02,
            "landing_longitude": 108.75,
            "landing_latitude": 34.02,
            "route_summary": "弓字形航线，东西向 6 条架次线",
            "remarks": "未发现烟点",
        },
        headers=auth_headers,
    )
    assert created.status_code == 201
    flight = created.json()["data"]
    assert flight["sensor_type"] == "烟感"
    assert flight["duration_minutes"] == 35
    assert flight["altitude_m"] == 120

    listing = client.get(f"/api/drone-flights?project_id={project_id}", headers=auth_headers)
    assert any(item["id"] == flight["id"] for item in listing.json()["data"])

    detail = client.get(f"/api/drone-flights/{flight['id']}", headers=auth_headers)
    assert detail.status_code == 200

    updated = client.put(
        f"/api/drone-flights/{flight['id']}",
        json={"project_id": project_id, "flight_code": "LM001-2026-0901-01", "remarks": "发现一处烟点，已现场核实", "image_count": 330},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["remarks"].startswith("发现一处烟点")
    assert updated.json()["data"]["drone_model"] == "DJI M350 RTK"

    deleted = client.delete(f"/api/drone-flights/{flight['id']}", headers=auth_headers)
    assert deleted.status_code == 200
    gone = client.get(f"/api/drone-flights/{flight['id']}", headers=auth_headers)
    assert gone.status_code == 404


def test_drone_flight_validation_branches(client, auth_headers, seeded):
    project_id = seeded["project"].id

    missing_code = client.post(
        "/api/drone-flights",
        json={"project_id": project_id, "flight_code": " "},
        headers=auth_headers,
    )
    assert missing_code.status_code == 422

    bad_sensor = client.post(
        "/api/drone-flights",
        json={"project_id": project_id, "flight_code": "F-01", "sensor_type": "红外线"},
        headers=auth_headers,
    )
    assert bad_sensor.status_code == 422

    bad_lon = client.post(
        "/api/drone-flights",
        json={"project_id": project_id, "flight_code": "F-02", "takeoff_longitude": 200},
        headers=auth_headers,
    )
    assert bad_lon.status_code == 422

    bad_plot = client.post(
        "/api/drone-flights",
        json={"project_id": project_id, "flight_code": "F-03", "plot_id": "00000000-0000-0000-0000-000000000000"},
        headers=auth_headers,
    )
    assert bad_plot.status_code == 422

    unknown_project = client.post(
        "/api/drone-flights",
        json={"project_id": "00000000-0000-0000-0000-000000000000", "flight_code": "F-04"},
        headers=auth_headers,
    )
    assert unknown_project.status_code == 404

    unknown_geo = client.post(
        "/api/drone-flights",
        json={"project_id": project_id, "flight_code": "F-05", "geo_file_id": "00000000-0000-0000-0000-000000000000"},
        headers=auth_headers,
    )
    assert unknown_geo.status_code == 404


def test_drone_flight_project_isolation(client, auth_headers, seeded, db):
    member_role = db.query(Role).filter(Role.code == "investigator").one()
    outsider = User(username="outsider", password_hash=hash_password("Forestry@2026"), real_name="无关人员", role_id=member_role.id)
    db.add(outsider)
    db.flush()
    other_project = Project(project_code="OTHER-001", project_name="其他项目", owner_id=outsider.id, province="四川省")
    db.add(other_project)
    db.flush()
    db.add(ProjectMember(project_id=other_project.id, user_id=outsider.id, responsibility="owner"))
    db.commit()

    admin_flight = client.post(
        "/api/drone-flights",
        json={"project_id": seeded["project"].id, "flight_code": "ADMIN-01"},
        headers=auth_headers,
    )
    assert admin_flight.status_code == 201, admin_flight.text

    outsider_login = client.post("/api/auth/login", json={"username": "outsider", "password": "Forestry@2026"})
    outsider_headers = {"Authorization": f"Bearer {outsider_login.json()['data']['access_token']}"}
    outsider_flight = client.post(
        "/api/drone-flights",
        json={"project_id": other_project.id, "flight_code": "OTHER-01"},
        headers=outsider_headers,
    )
    assert outsider_flight.status_code == 201, outsider_flight.text
    flight = outsider_flight.json()["data"]

    listed = client.get("/api/drone-flights", headers=outsider_headers).json()["data"]
    assert any(item["id"] == flight["id"] for item in listed)
    assert all(item["id"] != admin_flight.json()["data"]["id"] for item in listed)

    forbidden = client.get(f"/api/drone-flights/{admin_flight.json()['data']['id']}", headers=outsider_headers)
    assert forbidden.status_code == 404

    cross_update = client.put(
        f"/api/drone-flights/{admin_flight.json()['data']['id']}",
        json={"flight_code": "HACKED"},
        headers=outsider_headers,
    )
    assert cross_update.status_code == 404
