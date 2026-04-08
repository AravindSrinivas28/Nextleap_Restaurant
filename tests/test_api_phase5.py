from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from zomato_rec.api.schemas import RecommendAPIResponse, RecommendationOut, RecommendMeta
from zomato_rec.app import app
from zomato_rec.paths import find_project_root


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _minimal_parquet_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": ["x1"],
            "name": ["Solo"],
            "city": ["Delhi"],
            "area": ["CP"],
            "raw_cuisines": [""],
            "cuisines": [["italian"]],
            "cost_for_two": [900.0],
            "rating": [4.5],
            "review_count": [10],
        }
    )


def test_get_root_serves_ui(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "Savor Pulse" in r.text or "Curate your" in r.text


def test_budget_bands(client: TestClient) -> None:
    r = client.get("/api/v1/budget-bands")
    assert r.status_code == 200
    data = r.json()
    for band in ("low", "medium", "high"):
        assert band in data
        assert "min" in data[band] and "max" in data[band]


def test_locations_list_200(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    pq = tmp_path / "restaurants.parquet"
    df = pd.concat(
        [
            _minimal_parquet_df(),
            pd.DataFrame(
                {
                    "id": ["x2"],
                    "name": ["Two"],
                    "city": ["Mumbai"],
                    "area": [None],
                    "raw_cuisines": [""],
                    "cuisines": [["chinese"]],
                    "cost_for_two": [600.0],
                    "rating": [4.0],
                    "review_count": [5],
                }
            ),
        ],
        ignore_index=True,
    )
    df.to_parquet(pq, index=False)
    monkeypatch.setenv("DATA_PATH", str(pq))
    r = client.get("/api/v1/locations")
    assert r.status_code == 200
    locs = r.json()["locations"]
    assert "Delhi" in locs and "Mumbai" in locs
    assert locs == sorted(locs, key=str.lower)


def test_locations_list_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    monkeypatch.setenv("DATA_PATH", str(tmp_path / "missing.parquet"))
    r = client.get("/api/v1/locations")
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "data_unavailable"


def test_recommend_validation_422(client: TestClient) -> None:
    r = client.post("/api/v1/recommend", json={"location": "", "budget": "medium"})
    assert r.status_code == 422


def test_recommend_missing_parquet_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    missing = tmp_path / "nope.parquet"
    monkeypatch.setenv("DATA_PATH", str(missing))
    r = client.post(
        "/api/v1/recommend",
        json={
            "location": "Delhi",
            "budget": "medium",
            "cuisines": [],
            "min_rating": 4.0,
        },
    )
    assert r.status_code == 503
    body = r.json()
    assert body["detail"]["code"] == "data_unavailable"


def test_recommend_empty_matches_200(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    pq = tmp_path / "restaurants.parquet"
    _minimal_parquet_df().to_parquet(pq, index=False)
    monkeypatch.setenv("DATA_PATH", str(pq))
    r = client.post(
        "/api/v1/recommend",
        json={
            "location": "Atlantis",
            "budget": "medium",
            "cuisines": [],
            "min_rating": None,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["recommendations"] == []
    assert data.get("message")
    assert isinstance(data.get("suggestions"), list)
    assert data["meta"]["total_matched"] == 0


def test_recommend_mock_orchestrator_200(client: TestClient) -> None:
    fake = RecommendAPIResponse(
        recommendations=[
            RecommendationOut(
                id="id1",
                name="Test Bistro",
                cuisines=["Italian"],
                rating=4.2,
                estimated_cost=1100.0,
                rank=1,
                explanation="Fits medium budget.",
            )
        ],
        summary="One pick for you.",
        message=None,
        suggestions=[],
        meta=RecommendMeta(
            total_matched=5,
            truncated=False,
            llm_fallback=False,
            warnings=[],
        ),
    )

    with patch("zomato_rec.app.run_recommendation", return_value=fake):
        r = client.post(
            "/api/v1/recommend",
            json={
                "location": "Delhi",
                "budget": "medium",
                "cuisines": ["Italian"],
                "min_rating": 4.0,
            },
        )
    assert r.status_code == 200
    data = r.json()
    assert len(data["recommendations"]) == 1
    assert data["recommendations"][0]["name"] == "Test Bistro"
    assert data["recommendations"][0]["explanation"]


def test_find_project_root_stable() -> None:
    root = find_project_root()
    assert (root / "pyproject.toml").is_file()
