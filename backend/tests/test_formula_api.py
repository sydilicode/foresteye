from copy import deepcopy


def formula_payload(**overrides):
    payload = {
        "formula_code": "TEST-VOLUME-2V",
        "formula_name": "测试二元材积公式",
        "standard_number": "TEST-FORESTRY-001",
        "standard_version": "2026-test-v1",
        "applicable_region": ["浙江省"],
        "applicable_species": ["马尾松"],
        "forest_origin": "天然林",
        "formula_type": "two_variable",
        "required_fields": ["diameter_at_breast_height", "tree_height"],
        "expression": "a * diameter_at_breast_height ** 2 * tree_height",
        "parameters": {"a": "0.00005"},
        "dbh_min": "5",
        "dbh_max": "80",
        "height_min": "2",
        "height_max": "60",
        "effective_date": "2020-01-01",
        "expiry_date": "2030-12-31",
        "rounding_rule": "decimal_4",
        "result_unit": "m3",
        "source_document": "自动化测试专用公式，非正式林业标准",
    }
    payload.update(overrides)
    return payload


def approve_formula(client, auth_headers, payload):
    created = client.post("/api/formulas", json=payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    formula = created.json()["data"]
    submitted = client.post(f"/api/formulas/{formula['id']}/submit", headers=auth_headers)
    assert submitted.status_code == 200
    reviewed = client.post(
        f"/api/formulas/{formula['id']}/review",
        json={"action": "approve", "reason": "测试环境已核对公式来源和适用范围"},
        headers=auth_headers,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["data"]["review_status"] == "approved"
    return reviewed.json()["data"]


def test_formula_review_calculation_history_and_batch(client, auth_headers, seeded):
    payload = formula_payload()
    created = client.post("/api/formulas", json=payload, headers=auth_headers)
    assert created.status_code == 201
    formula = created.json()["data"]
    assert formula["review_status"] == "draft"

    unavailable = client.post(
        f"/api/observations/{seeded['history'].id}/formula-preview",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert unavailable.status_code == 422
    assert "没有匹配" in unavailable.json()["detail"]

    tested = client.post(
        "/api/formulas/test",
        json={
            "expression": payload["expression"],
            "required_fields": payload["required_fields"],
            "parameters": payload["parameters"],
            "inputs": {"diameter_at_breast_height": 20, "tree_height": 12},
            "rounding_rule": "decimal_4",
        },
        headers=auth_headers,
    )
    assert tested.status_code == 200
    assert tested.json()["data"]["result"] == "0.2400"

    assert client.post(f"/api/formulas/{formula['id']}/submit", headers=auth_headers).status_code == 200
    approved = client.post(
        f"/api/formulas/{formula['id']}/review",
        json={"action": "approve", "reason": "测试环境已核对公式来源和适用范围"},
        headers=auth_headers,
    )
    assert approved.status_code == 200

    preview = client.post(
        f"/api/observations/{seeded['history'].id}/formula-preview",
        json={},
        headers=auth_headers,
    )
    assert preview.status_code == 200
    assert preview.json()["data"]["formula"]["id"] == formula["id"]
    assert preview.json()["data"]["warnings"] == []

    calculated = client.post(
        f"/api/observations/{seeded['history'].id}/calculate-volume",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert calculated.status_code == 200
    calculation = calculated.json()["data"]
    assert calculation["formula_version"] == "2026-test-v1"
    assert calculation["calculation_status"] == "calculated"
    history = client.get(
        f"/api/observations/{seeded['history'].id}/calculations", headers=auth_headers
    )
    assert history.status_code == 200
    assert history.json()["data"][0]["id"] == calculation["id"]

    batch = client.post(
        f"/api/plots/{seeded['plot'].id}/calculate-volumes",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert batch.status_code == 200
    assert batch.json()["data"]["calculated"] == 1
    assert batch.json()["data"]["failed"] == 0

    listed = client.get("/api/formulas?status=approved", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == formula["id"]
    immutable = client.put(
        f"/api/formulas/{formula['id']}", json=payload, headers=auth_headers
    )
    assert immutable.status_code == 409


def test_out_of_range_requires_confirmation_and_retired_formula_does_not_match(
    client, auth_headers, seeded
):
    payload = formula_payload(
        formula_code="TEST-VOLUME-RANGE",
        standard_version="2026-test-range",
        dbh_max="10",
    )
    formula = approve_formula(client, auth_headers, payload)
    preview = client.post(
        f"/api/observations/{seeded['history'].id}/formula-preview",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert preview.status_code == 200
    assert "高于公式上限" in preview.json()["data"]["warnings"][0]

    blocked = client.post(
        f"/api/observations/{seeded['history'].id}/calculate-volume",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert blocked.status_code == 422
    confirmed = client.post(
        f"/api/observations/{seeded['history'].id}/calculate-volume",
        json={"formula_id": formula["id"], "confirm_out_of_range": True},
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["data"]["calculation_status"] == "confirmed_out_of_range"

    retired = client.post(
        f"/api/formulas/{formula['id']}/retire",
        json={"reason": "测试公式停止使用"},
        headers=auth_headers,
    )
    assert retired.status_code == 200
    assert retired.json()["data"]["review_status"] == "retired"
    unavailable = client.post(
        f"/api/observations/{seeded['history'].id}/formula-preview",
        json={"formula_id": formula["id"]},
        headers=auth_headers,
    )
    assert unavailable.status_code == 422


def test_formula_validation_rejects_unsafe_or_inconsistent_configuration(
    client, auth_headers
):
    unsafe = formula_payload(expression="__import__('os').system('whoami')")
    assert client.post("/api/formulas", json=unsafe, headers=auth_headers).status_code == 422

    invalid_range = deepcopy(formula_payload(formula_code="TEST-BAD-RANGE"))
    invalid_range["dbh_min"] = "50"
    invalid_range["dbh_max"] = "10"
    response = client.post("/api/formulas", json=invalid_range, headers=auth_headers)
    assert response.status_code == 422
    assert "最小值" in response.json()["detail"]
