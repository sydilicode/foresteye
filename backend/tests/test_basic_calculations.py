from datetime import date

from app.models.models import Tree, TreeObservation


def test_basic_calculation_catalog_search_and_plot_calculation(client, auth_headers, seeded):
    catalog = client.get("/api/basic-calculations/catalog?search=材积", headers=auth_headers)
    assert catalog.status_code == 200
    assert any(item["code"] == "log_volume_gb4814_small" for item in catalog.json()["data"])

    response = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "basal_area", "plot_id": seeded["plot"].id},
        headers=auth_headers,
    )
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["rows_used"] == 1
    assert result["result_unit"] == "m²"
    assert float(result["result"]) > 0


def test_basic_calculation_input_formula(client, auth_headers):
    response = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "afforestation_survival_rate",
            "inputs": {"survived_plants": 85, "planted_plants": 100},
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["result"] == 85
    assert result["rows_used"] is None


def test_project_plot_edit_and_ledger_species_filter(client, auth_headers, seeded):
    project_payload = {
        "project_code": "TEST-001-EDIT",
        "project_name": "测试项目已修改",
        "survey_type": "年度复测",
        "organization": "调查中心",
        "province": "浙江省",
        "city": "杭州市",
        "county": "临安区",
        "start_date": "2025-01-01",
        "end_date": "2025-12-31",
    }
    updated_project = client.put(f"/api/projects/{seeded['project'].id}", json=project_payload, headers=auth_headers)
    assert updated_project.status_code == 200
    assert updated_project.json()["data"]["project_name"] == "测试项目已修改"

    plot_payload = {
        "plot_code": "P-EDIT",
        "forest_farm": "新林场",
        "compartment": "2",
        "subcompartment": "3",
        "plot_area": 600,
        "dominant_species": "马尾松",
        "forest_origin": "人工林",
        "survey_date": "2025-06-12",
    }
    updated_plot = client.put(f"/api/plots/{seeded['plot'].id}", json=plot_payload, headers=auth_headers)
    assert updated_plot.status_code == 200
    assert updated_plot.json()["data"]["plot_code"] == "P-EDIT"

    filtered = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows?species_name=马尾松",
        headers=auth_headers,
    )
    assert filtered.status_code == 200
    assert all(item["species_name"] == "马尾松" for item in filtered.json()["data"])


def test_basic_calculation_tree_and_date_filters(client, auth_headers, seeded):
    response = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "basal_area",
            "plot_id": seeded["plot"].id,
            "species_name": "马尾松",
            "tree_code": "T-001",
            "survey_date_from": "2025-01-01",
            "survey_date_to": "2025-12-31",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["rows_used"] == 1

    invalid_range = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "basal_area",
            "plot_id": seeded["plot"].id,
            "survey_date_from": "2026-01-01",
            "survey_date_to": "2025-01-01",
        },
        headers=auth_headers,
    )
    assert invalid_range.status_code == 422


def test_plot_map_data_returns_coordinates_and_diameter_history(client, auth_headers, seeded, db):
    seeded["tree"].position_x = 12.5
    seeded["tree"].position_y = 24.0
    db.commit()

    response = client.get(f"/api/plots/{seeded['plot'].id}/map-data", headers=auth_headers)

    assert response.status_code == 200
    result = response.json()["data"]
    assert result["plot"]["id"] == seeded["plot"].id
    assert result["missing_coordinate_trees"] == 0
    assert len(result["points"]) == 1
    point = result["points"][0]
    assert point["tree_code"] == "T-001"
    assert point["position_x"] == 12.5
    assert point["position_y"] == 24.0
    assert point["diameter_history"][0]["diameter_at_breast_height"] == 20.5
    assert point["diameter_history"][0]["tree_height"] == 12.4
    assert point["diameter_history"][0]["crown_base_height"] == 5.6


def test_plot_map_data_shows_pending_import_measurements(client, auth_headers, seeded, db):
    db.delete(seeded["history"])
    seeded["tree"].position_x = 8
    seeded["tree"].position_y = 16
    seeded["tree"].extra_data = {
        "diameter_at_breast_height": "22.1",
        "tree_height": "11.4",
        "crown_base_height": "4.8",
        "crown_width": "3.6",
    }
    db.commit()

    response = client.get(f"/api/plots/{seeded['plot'].id}/map-data", headers=auth_headers)

    assert response.status_code == 200
    point = response.json()["data"]["points"][0]
    assert point["observation"]["diameter_at_breast_height"] == 22.1
    assert point["observation"]["tree_height"] == 11.4
    assert point["observation"]["crown_base_height"] == 4.8
    assert point["diameter_history"][0]["crown_width"] == 3.6


def test_plot_map_data_supports_species_search_and_sort(client, auth_headers, seeded, db):
    seeded["tree"].position_x = 12.5
    seeded["tree"].position_y = 24.0
    db.commit()

    response = client.get(
        f"/api/plots/{seeded['plot'].id}/map-data?search=马尾&sort_by=species_name&sort_order=desc",
        headers=auth_headers,
    )

    assert response.status_code == 200
    result = response.json()["data"]
    assert len(result["points"]) == 1
    assert result["points"][0]["species_name"] == "马尾松"


def _add_tree_with_observation(db, seeded, tree_code, dbh, height, status=""):
    tree = Tree(
        plot_id=seeded["plot"].id,
        tree_code=tree_code,
        species_name="马尾松",
        first_survey_date=date(2025, 6, 12),
        current_status=status,
    )
    db.add(tree)
    db.flush()
    observation = TreeObservation(
        tree_id=tree.id,
        survey_date=date(2025, 6, 12),
        diameter_at_breast_height=dbh,
        tree_height=height,
        tree_status=status,
        surveyor_id=seeded["admin"].id,
        review_status="approved",
    )
    db.add(observation)
    db.commit()
    return tree, observation


def test_basic_calculation_stand_metrics(client, auth_headers, seeded):
    plot_id = seeded["plot"].id

    mean = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "mean_basal_area", "plot_id": plot_id},
        headers=auth_headers,
    )
    assert mean.status_code == 200
    assert mean.json()["data"]["rows_used"] == 1

    density = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "stand_density",
            "plot_id": plot_id,
            "inputs": {"plot_area_sqm": 400},
        },
        headers=auth_headers,
    )
    assert density.status_code == 200
    assert density.json()["data"]["result"] == 25

    closeness = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "stand_closeness",
            "plot_id": plot_id,
            "inputs": {"plot_area_sqm": 400, "reference_basal_area_ha": 20},
        },
        headers=auth_headers,
    )
    assert closeness.status_code == 200
    assert 0 < float(closeness.json()["data"]["result"]) < 100


def test_basic_calculation_volume_formulas(client, auth_headers, seeded):
    plot_id = seeded["plot"].id

    volume = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "volume_form_factor",
            "plot_id": plot_id,
            "inputs": {"form_factor": 0.45},
        },
        headers=auth_headers,
    )
    assert volume.status_code == 200
    assert volume.json()["data"]["result_unit"] == "m³"
    assert any("形数" in warning for warning in volume.json()["data"]["warnings"])

    log_volume = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "log_volume_gb4814_small",
            "plot_id": plot_id,
            "inputs": {"log_length_m": 2},
        },
        headers=auth_headers,
    )
    assert log_volume.status_code == 200
    assert float(log_volume.json()["data"]["result"]) > 0


def test_basic_calculation_height_curve(client, auth_headers, seeded, db):
    _add_tree_with_observation(db, seeded, "T-002", 15.2, 9.8)

    response = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "height_curve_log",
            "plot_id": seeded["plot"].id,
            "inputs": {"predict_dbh_cm": 18},
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    result = response.json()["data"]["result"]
    assert response.json()["data"]["details"]["tree_count"] == 2
    assert 0 <= result["r_squared"] <= 1
    assert result["predicted_height_m"] > 0

    same_dbh = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "height_curve_log", "plot_id": seeded["plot"].id, "tree_code": "T-001"},
        headers=auth_headers,
    )
    assert same_dbh.status_code == 422


def test_basic_calculation_macro_rates(client, auth_headers):
    coverage = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "forest_coverage_rate", "inputs": {"forest_area": 30, "land_area": 100}},
        headers=auth_headers,
    )
    assert coverage.status_code == 200
    assert coverage.json()["data"]["result"] == 30

    green = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "forest_green_rate",
            "inputs": {"forest_area": 20, "tree_cover_area": 5, "shrub_cover_area": 5, "land_area": 100},
        },
        headers=auth_headers,
    )
    assert green.status_code == 200
    assert green.json()["data"]["result"] == 30

    retention = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "afforestation_retention_rate", "inputs": {"preserved_plants": 78, "planted_plants": 100}},
        headers=auth_headers,
    )
    assert retention.status_code == 200
    assert retention.json()["data"]["result"] == 78


def test_basic_calculation_skips_dead_trees(client, auth_headers, seeded, db):
    _add_tree_with_observation(db, seeded, "T-DEAD", 18.0, 10.0, status="枯死")

    excluded = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "basal_area", "plot_id": seeded["plot"].id},
        headers=auth_headers,
    )
    assert excluded.status_code == 200
    assert excluded.json()["data"]["rows_used"] == 1
    assert excluded.json()["data"]["skipped_reasons"].get("标记死亡/枯死") == 1

    included = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "basal_area", "plot_id": seeded["plot"].id, "include_dead": True},
        headers=auth_headers,
    )
    assert included.status_code == 200
    assert included.json()["data"]["rows_used"] == 2


def test_basic_calculation_input_mode_skips_plot_rows(client, auth_headers, seeded):
    response = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "forest_coverage_rate", "inputs": {"forest_area": 30, "land_area": 100}},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["plot"] is None
    assert response.json()["data"]["rows_used"] is None


def test_basic_calculation_error_branches(client, auth_headers, seeded):
    unknown = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "no_such_formula"},
        headers=auth_headers,
    )
    assert unknown.status_code == 404

    missing_plot = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "basal_area"},
        headers=auth_headers,
    )
    assert missing_plot.status_code == 422

    unknown_plot = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "basal_area", "plot_id": "00000000-0000-0000-0000-000000000000"},
        headers=auth_headers,
    )
    assert unknown_plot.status_code == 404

    bad_factor = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "volume_form_factor",
            "plot_id": seeded["plot"].id,
            "inputs": {"form_factor": 1.5},
        },
        headers=auth_headers,
    )
    assert bad_factor.status_code == 422

    bad_length = client.post(
        "/api/basic-calculations/calculate",
        json={
            "formula_code": "log_volume_gb4814_small",
            "plot_id": seeded["plot"].id,
            "inputs": {"log_length_m": 0},
        },
        headers=auth_headers,
    )
    assert bad_length.status_code == 422

    missing_input = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "forest_coverage_rate", "inputs": {"forest_area": 30}},
        headers=auth_headers,
    )
    assert missing_input.status_code == 422

    numerator_too_big = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "forest_coverage_rate", "inputs": {"forest_area": 120, "land_area": 100}},
        headers=auth_headers,
    )
    assert numerator_too_big.status_code == 422

    non_numeric = client.post(
        "/api/basic-calculations/calculate",
        json={"formula_code": "forest_coverage_rate", "inputs": {"forest_area": "abc", "land_area": 100}},
        headers=auth_headers,
    )
    assert non_numeric.status_code == 422
