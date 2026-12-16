import io
from datetime import date

from openpyxl import Workbook
from sqlalchemy import select

from app.models.models import DataChangeLog, Tree, TreeObservation


def test_login_and_me(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "Forestry@2026"})
    assert response.status_code == 200
    token = response.json()["data"]["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["data"]["role"] == "admin"
    assert client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200


def test_project_plot_tree_crud(client, auth_headers):
    project = client.post(
        "/api/projects",
        json={"project_code": "NEW-001", "project_name": "New Project", "province": "Zhejiang"},
        headers=auth_headers,
    )
    assert project.status_code == 201
    project_id = project.json()["data"]["id"]
    plot = client.post(
        f"/api/projects/{project_id}/plots",
        json={"plot_code": "NP-01", "longitude": 119.2, "latitude": 26.1},
        headers=auth_headers,
    )
    assert plot.status_code == 201
    tree = client.post(
        f"/api/plots/{plot.json()['data']['id']}/trees",
        json={"tree_code": "N-001", "species_name": "鏉夋湪"},
        headers=auth_headers,
    )
    assert tree.status_code == 201


def test_duplicate_tree_and_same_day_observation_conflict(client, auth_headers, seeded):
    duplicate = client.post(
        f"/api/plots/{seeded['plot'].id}/trees",
        json={"tree_code": "T-001", "species_name": "Fir"},
        headers=auth_headers,
    )
    assert duplicate.status_code == 409
    observation = {
        "survey_date": "2025-06-12",
        "diameter_at_breast_height": 21,
        "tree_height": 13,
    }
    response = client.post(
        f"/api/trees/{seeded['tree'].id}/observations", json=observation, headers=auth_headers
    )
    assert response.status_code == 409


def test_observation_rows_keep_each_survey_year(client, auth_headers, seeded):
    second = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={"survey_date": "2026-06-12", "diameter_at_breast_height": 22, "tree_height": 13.5},
        headers=auth_headers,
    )
    assert second.status_code == 201
    response = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?sort_by=survey_date&sort_order=asc",
        headers=auth_headers,
    )
    assert response.status_code == 200
    rows = [row for row in response.json()["data"] if row["tree_code"] == "T-001"]
    assert [row["latest_observation"]["survey_date"] for row in rows] == ["2025-06-12", "2026-06-12"]
    history = client.get(f"/api/trees/{seeded['tree'].id}/history", headers=auth_headers)
    assert history.status_code == 200
    assert "validation_findings" in history.json()["data"][0]


def test_observation_rows_sort_record_number_naturally(client, auth_headers, seeded, db):
    seeded["tree"].record_number = "10"
    second = Tree(
        plot_id=seeded["plot"].id,
        record_number="2",
        tree_code="T-002",
        species_name="鏉夋湪",
    )
    db.add(second)
    db.flush()
    db.add(
        TreeObservation(
            tree_id=second.id,
            survey_date=date(2025, 6, 12),
            diameter_at_breast_height=18,
            tree_height=11,
            surveyor_id=seeded["admin"].id,
        )
    )
    db.commit()
    response = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?sort_by=record_number&sort_order=asc",
        headers=auth_headers,
    )
    assert response.status_code == 200
    records = [item["record_number"] for item in response.json()["data"]]
    assert records[:2] == ["2", "10"]


def test_observation_rows_support_more_than_one_thousand_trees(client, auth_headers, seeded, db):
    db.add_all(
        [
            Tree(
                plot_id=seeded["plot"].id,
                record_number=str(index),
                tree_code=f"BULK-{index:04d}",
                species_name="杉木",
            )
            for index in range(1, 1002)
        ]
    )
    db.commit()
    response = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?sort_by=record_number&sort_order=asc",
        headers=auth_headers,
    )
    assert response.status_code == 200
    rows = response.json()["data"]
    assert len(rows) == 1002  # 1001 imported trees plus the seeded tree
    assert rows[0]["tree_code"] == "BULK-0001"
    assert rows[-1]["tree_code"] == "T-001"


def test_observation_rows_page_returns_row_and_tree_totals(client, auth_headers, seeded, db):
    db.add_all(
        [
            Tree(plot_id=seeded["plot"].id, record_number=str(index), tree_code=f"PAGE-{index:04d}", species_name="杉木")
            for index in range(1, 7)
        ]
    )
    db.commit()
    response = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?page=2&per_page=3",
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["page"] == 2
    assert payload["per_page"] == 3
    assert payload["tree_count"] == 7
    assert payload["total"] == 7
    assert len(payload["items"]) == 3


def test_natural_sort_key_puts_numbers_before_empty_and_keeps_numeric_order():
    from app.services.domain_service import DomainService

    values = ["", "10", "2", "1"]
    assert sorted(values, key=DomainService._natural_sort_key) == ["1", "2", "10", ""]


def test_batch_number_writes_selected_trees_in_selection_order(client, auth_headers, seeded, db):
    second = Tree(plot_id=seeded["plot"].id, tree_code="T-002", species_name="杉木")
    third = Tree(plot_id=seeded["plot"].id, tree_code="T-003", species_name="杉木")
    db.add_all([second, third])
    db.commit()
    response = client.post(
        "/api/trees/batch-number",
        json={"tree_ids": [third.id, seeded["tree"].id, second.id], "start_number": 100, "step": 10},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["updated"] == 3
    db.expire_all()
    assert third.record_number == "100"
    assert seeded["tree"].record_number == "110"
    assert second.record_number == "120"


def test_batch_date_updates_formal_and_promotes_pending_import(client, auth_headers, seeded, db):
    formal = client.post(
        "/api/observations/batch-date",
        json={"observation_ids": [seeded["history"].id], "survey_date": "2026-01-15"},
        headers=auth_headers,
    )
    assert formal.status_code == 200
    assert formal.json()["data"] == {"updated": 1, "created": 0, "skipped": 0}
    db.expire_all()
    assert seeded["history"].survey_date.isoformat() == "2026-01-15"

    pending = Tree(
        plot_id=seeded["plot"].id,
        record_number="3",
        tree_code="T-003",
        species_name="鏉夋湪",
        extra_data={"diameter_at_breast_height": "16.5", "tree_height": "10.2", "position_x": "5"},
    )
    db.add(pending)
    db.commit()
    promoted = client.post(
        "/api/observations/batch-date",
        json={"pending_tree_ids": [pending.id], "survey_date": "2025-06-12"},
        headers=auth_headers,
    )
    assert promoted.status_code == 200
    assert promoted.json()["data"] == {"updated": 0, "created": 1, "skipped": 0}
    db.expire_all()
    assert len(pending.extra_data) == 1
    assert pending.extra_data["position_x"] == "5"
    assert db.query(TreeObservation).filter(TreeObservation.tree_id == pending.id).count() == 1

    empty = Tree(
        plot_id=seeded["plot"].id,
        record_number="4",
        tree_code="T-004",
        species_name="杉木",
        current_status="",
    )
    db.add(empty)
    db.commit()
    promoted_empty = client.post(
        "/api/observations/batch-date",
        json={"pending_tree_ids": [empty.id], "survey_date": "2025-06-12"},
        headers=auth_headers,
    )
    assert promoted_empty.status_code == 200
    assert promoted_empty.json()["data"] == {"updated": 0, "created": 1, "skipped": 0}
    db.expire_all()
    assert empty.current_status == "活立木"
    assert db.query(TreeObservation).filter(TreeObservation.tree_id == empty.id).count() == 1


def test_field_and_record_validation(client, auth_headers, seeded):
    field = client.post(
        "/api/validation/field",
        json={
            "tree_id": seeded["tree"].id,
            "field_name": "diameter_at_breast_height",
            "value": -10,
            "record": {"survey_date": "2026-06-12", "tree_height": 12},
        },
        headers=auth_headers,
    )
    assert field.status_code == 200
    assert any(item["severity"] == "ERROR" for item in field.json()["data"]["findings"])
    record = client.post(
        "/api/validation/record",
        json={
            "tree_id": seeded["tree"].id,
            "record": {
                "survey_date": "2026-06-12",
                "diameter_at_breast_height": 18.2,
                "tree_height": 12,
                "crown_base_height": 15,
            },
        },
        headers=auth_headers,
    )
    codes = {item["rule_code"] for item in record.json()["data"]["findings"]}
    assert "CROWN_BASE_ABOVE_HEIGHT" in codes
    assert "DIAMETER_AT_BREAST_HEIGHT_DECREASED" in codes


def test_error_blocks_submit_and_high_risk_requires_reason(client, auth_headers, seeded):
    error_observation = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={"survey_date": "2026-06-12", "diameter_at_breast_height": -10, "tree_height": 12},
        headers=auth_headers,
    )
    assert error_observation.status_code == 201
    observation_id = error_observation.json()["data"]["observation"]["id"]
    assert client.post(f"/api/observations/{observation_id}/submit", headers=auth_headers).status_code == 422
    issues = client.get("/api/validation/issues?severity=ERROR", headers=auth_headers)
    assert issues.status_code == 200
    issue_id = issues.json()["data"][0]["id"]
    resolved = client.post(
        f"/api/validation/issues/{issue_id}/resolve",
        json={"resolution_type": "confirmed_correct", "resolution_reason": "娴嬭瘯澶勭悊璇存槑"},
        headers=auth_headers,
    )
    assert resolved.status_code == 200


def test_high_risk_reason_submit_and_reviewer_approval(client, auth_headers, seeded):
    created = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={
            "survey_date": "2026-06-12",
            "diameter_at_breast_height": 18.2,
            "tree_height": 12.8,
            "anomaly_reason": "鐜板満澶嶆牳鏃犺",
        },
        headers=auth_headers,
    )
    observation_id = created.json()["data"]["observation"]["id"]
    submitted = client.post(f"/api/observations/{observation_id}/submit", headers=auth_headers)
    assert submitted.status_code == 200
    reviewer_login = client.post(
        "/api/auth/login", json={"username": "reviewer", "password": "Forestry@2026"}
    )
    reviewer_headers = {"Authorization": f"Bearer {reviewer_login.json()['data']['access_token']}"}
    reviewed = client.post(
        f"/api/observations/{observation_id}/review",
        json={"action": "approve", "reason": "approved"},
        headers=reviewer_headers,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["data"]["review_status"] == "approved"


def test_rule_management_and_safe_test_endpoint(client, auth_headers):
    payload = {
        "rule_code": "TEST_RANGE_RULE",
        "rule_name": "娴嬭瘯鑼冨洿瑙勫垯",
        "category": "range_check",
        "target_field": "diameter_at_breast_height",
        "condition_expression": {
            "all": [
                {"field": "diameter_at_breast_height", "operator": "greater_than", "value": 30}
            ]
        },
        "severity": "WARNING",
        "message_template": "test threshold exceeded",
    }
    created = client.post("/api/validation-rules", json=payload, headers=auth_headers)
    assert created.status_code == 201
    rule_id = created.json()["data"]["id"]
    assert client.get("/api/validation-rules", headers=auth_headers).status_code == 200
    tested = client.post(
        "/api/validation-rules/test",
        json={"condition_expression": payload["condition_expression"], "record": {"diameter_at_breast_height": 35}},
        headers=auth_headers,
    )
    assert tested.json()["data"]["matched"] is True
    assert client.post(f"/api/validation-rules/{rule_id}/disable", headers=auth_headers).status_code == 200


def test_observation_update_creates_audit_log(client, auth_headers, seeded, db):
    created = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={"survey_date": "2026-06-12", "diameter_at_breast_height": 21.2, "tree_height": 13},
        headers=auth_headers,
    ).json()["data"]["observation"]
    response = client.put(
        f"/api/observations/{created['id']}",
        json={
            "survey_date": "2026-06-12",
            "diameter_at_breast_height": 21.8,
            "tree_height": 13,
            "change_reason": "鐜板満璁板綍澶嶆牳",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    db.expire_all()
    log = db.scalar(select(DataChangeLog).where(DataChangeLog.record_id == created["id"], DataChangeLog.field_name == "diameter_at_breast_height"))
    assert log and log.change_reason == "鐜板満璁板綍澶嶆牳"


def test_crown_width_supports_auto_and_manual_values(client, auth_headers, seeded):
    auto_created = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={
            "survey_date": "2026-08-01",
            "diameter_at_breast_height": 21,
            "tree_height": 13,
            "crown_width_east_west": 4,
            "crown_width_north_south": 6,
        },
        headers=auth_headers,
    )
    assert auto_created.status_code == 201
    assert float(auto_created.json()["data"]["observation"]["crown_width"]) == 5

    manual_created = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={
            "survey_date": "2026-08-02",
            "diameter_at_breast_height": 21,
            "tree_height": 13,
            "crown_width_east_west": 4,
            "crown_width_north_south": 6,
            "crown_width": 7.25,
        },
        headers=auth_headers,
    )
    assert manual_created.status_code == 201
    assert float(manual_created.json()["data"]["observation"]["crown_width"]) == 7.25

    rows = client.get(f"/api/plots/{seeded['plot'].id}/observation-rows", headers=auth_headers)
    assert rows.status_code == 200
    manual_row = next(item for item in rows.json()["data"] if item["latest_observation"]["survey_date"].startswith("2026-08-02"))
    assert float(manual_row["latest_observation"]["crown_width"]) == 7.25


def test_tree_delete_purges_history_and_reuses_code_as_new_tree(client, auth_headers, seeded, db):
    tree = seeded["tree"]
    history_id = seeded["history"].id
    tree_id = tree.id
    tree_code = tree.tree_code
    species_name = tree.species_name
    deleted = client.delete(f"/api/trees/{tree.id}", headers=auth_headers)
    assert deleted.status_code == 200
    db.expire_all()
    assert db.get(TreeObservation, history_id) is None

    recreated = client.post(
        f"/api/plots/{seeded['plot'].id}/trees",
        json={"tree_code": tree_code, "species_name": species_name},
        headers=auth_headers,
    )
    assert recreated.status_code == 201
    assert recreated.json()["data"]["id"] != tree_id
    history = client.get(
        f"/api/trees/{recreated.json()['data']['id']}/history",
        headers=auth_headers,
    )
    assert history.status_code == 200
    assert history.json()["data"] == []


def test_excel_import_mapping_validation_and_commit(client, auth_headers, seeded, db):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["单木号", "树种", "胸径", "树高", "东西冠径", "南北冠径", "调查日期"])
    sheet.append(["T-010", "马尾松", 22.3, 13.5, 4.1, 3.8, "2026-07-15"])
    stream = io.BytesIO()
    workbook.save(stream)
    response = client.post(
        "/api/imports",
        data={"project_id": seeded["project"].id, "plot_id": seeded["plot"].id},
        files={"file": ("survey.xlsx", stream.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert response.status_code == 201
    batch = response.json()["data"]
    assert batch["mapping"]["胸径"] == "diameter_at_breast_height"
    validated = client.post(f"/api/imports/{batch['id']}/validate", headers=auth_headers)
    assert validated.status_code == 200
    assert validated.json()["data"]["error_rows"] == 0
    committed = client.post(f"/api/imports/{batch['id']}/commit", headers=auth_headers)
    assert committed.status_code == 200
    db.expire_all()
    assert db.scalar(select(TreeObservation).where(TreeObservation.source_type == "import")) is not None


def test_paste_import_accepts_partial_data_and_keeps_missing_values(client, auth_headers, seeded, db):
    response = client.post(
        "/api/imports/paste",
        data={
            "project_id": seeded["project"].id,
            "plot_id": seeded["plot"].id,
            "text": "单木号\t调查日期\t胸径\tX坐标\tY坐标\nT-011\t2025\t26.6\t12.5\t24.0",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    batch = response.json()["data"]
    validated = client.post(f"/api/imports/{batch['id']}/validate", headers=auth_headers)
    assert validated.status_code == 200
    assert validated.json()["data"]["error_rows"] == 0
    assert validated.json()["data"]["warning_rows"] >= 1
    preview = client.get(f"/api/imports/{batch['id']}/preview", headers=auth_headers)
    normalized = preview.json()["data"][0]["normalized_data"]
    assert normalized["diameter_at_breast_height"] == "26.6"
    assert normalized["position_x"] == "12.5"
    assert normalized.get("tree_height") is None
    committed = client.post(f"/api/imports/{batch['id']}/commit", headers=auth_headers)
    assert committed.status_code == 200
    imported_tree = db.scalar(select(Tree).where(Tree.plot_id == seeded["plot"].id, Tree.tree_code == "T-011"))
    assert imported_tree is not None
    assert imported_tree.species_name == ""
    imported_observation = db.scalar(select(TreeObservation).where(TreeObservation.tree_id == imported_tree.id))
    assert imported_observation is not None
    assert str(imported_observation.diameter_at_breast_height) == "26.600"
    assert imported_observation.tree_height is None


def test_import_without_date_keeps_measurements_visible_in_ledger(client, auth_headers, seeded, db):
    response = client.post(
        "/api/imports/paste",
        data={
            "project_id": seeded["project"].id,
            "plot_id": seeded["plot"].id,
            "text": "单木号\t胸径\t树高\tX坐标\tY坐标\nT-012\t22.1\t11.4\t8.0\t16.0",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    batch_id = response.json()["data"]["id"]
    validated = client.post(f"/api/imports/{batch_id}/validate", headers=auth_headers)
    assert validated.status_code == 200
    assert validated.json()["data"]["error_rows"] == 0
    committed = client.post(f"/api/imports/{batch_id}/commit", headers=auth_headers)
    assert committed.status_code == 200

    rows = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?search=T-012",
        headers=auth_headers,
    )
    assert rows.status_code == 200
    ledger_row = rows.json()["data"][0]
    assert ledger_row["latest_observation"]["diameter_at_breast_height"] == "22.1"
    assert ledger_row["latest_observation"]["tree_height"] == "11.4"
    assert ledger_row["position_x"] == 8.0

