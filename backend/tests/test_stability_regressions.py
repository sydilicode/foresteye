from app.import_engine.service import ImportService
from app.models.models import Tree


def test_validation_issue_pagination_keeps_legacy_list_and_exposes_totals(client, auth_headers, seeded):
    created = client.post(
        f"/api/trees/{seeded['tree'].id}/observations",
        json={"survey_date": "2026-06-12", "diameter_at_breast_height": -10, "tree_height": 12},
        headers=auth_headers,
    )
    assert created.status_code == 201

    legacy = client.get("/api/validation/issues?severity=ERROR", headers=auth_headers)
    assert legacy.status_code == 200
    assert isinstance(legacy.json()["data"], list)

    paged = client.get(
        "/api/validation/issues?severity=ERROR&page=1&per_page=1",
        headers=auth_headers,
    )
    assert paged.status_code == 200
    data = paged.json()["data"]
    assert set(data) >= {"items", "total", "page", "per_page"}
    assert data["page"] == 1
    assert data["per_page"] == 1
    assert data["total"] >= 1
    assert len(data["items"]) == 1


def test_observation_row_locator_returns_target_page(client, auth_headers, seeded, db):
    trees = [
        Tree(plot_id=seeded["plot"].id, tree_code=f"T-{index:03d}", species_name="油松")
        for index in range(2, 206)
    ]
    db.add_all(trees)
    db.commit()
    target = next(tree for tree in trees if tree.tree_code == "T-205")

    response = client.get(
        f"/api/plots/{seeded['plot'].id}/observation-rows/locator"
        f"?tree_id={target.id}&sort_by=tree_code&sort_order=asc&per_page=50",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["tree_id"] == target.id
    assert data["page"] == 5
    assert data["row_index"] == 4
    assert data["tree_count"] == 205


def test_year_only_import_keeps_date_precision(db):
    normalized = ImportService(db)._normalize(
        {"日期": "2025", "单木号": "63001"},
        {"日期": "survey_date", "单木号": "tree_code"},
    )
    assert normalized["survey_date"] == "2025-01-01"
    assert normalized["survey_date_precision"] == "year"
