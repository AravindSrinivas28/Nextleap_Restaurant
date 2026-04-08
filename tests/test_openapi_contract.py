from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from zomato_rec.api.schemas import RecommendAPIResponse, RecommendRequest
from zomato_rec.app import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_openapi_exposes_core_paths(client: TestClient) -> None:
    r = client.get("/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    paths = spec.get("paths", {})
    assert "/health" in paths
    assert "/api/v1/recommend" in paths
    assert "/api/v1/budget-bands" in paths
    assert "/api/v1/locations" in paths


def test_recommend_post_schema_has_expected_request_fields(client: TestClient) -> None:
    r = client.get("/openapi.json")
    spec = r.json()
    body = spec["paths"]["/api/v1/recommend"]["post"]["requestBody"]
    ref = body["content"]["application/json"]["schema"].get("$ref", "")
    assert "RecommendRequest" in ref


def test_contract_request_body_roundtrip() -> None:
    raw = {
        "location": "Delhi",
        "budget": "medium",
        "cuisines": ["Italian"],
        "min_rating": 4.0,
        "notes": "quiet",
    }
    req = RecommendRequest.model_validate(raw)
    assert req.location == "Delhi"
    assert req.budget == "medium"


def test_contract_response_matches_architecture_sample_shape() -> None:
    """Aligns with docs/ARCHITECTURE.md §5.5 example response keys."""
    sample = {
        "recommendations": [
            {
                "id": "r_123",
                "name": "Example Bistro",
                "cuisines": ["Italian", "Continental"],
                "rating": 4.2,
                "estimated_cost": 1200,
                "rank": 1,
                "explanation": "Fits budget.",
            }
        ],
        "summary": "Here are three strong Italian options in Delhi.",
        "message": None,
        "suggestions": [],
        "meta": {
            "total_matched": 12,
            "truncated": True,
            "llm_fallback": False,
            "warnings": [],
        },
    }
    out = RecommendAPIResponse.model_validate(sample)
    assert out.recommendations[0].id == "r_123"
    dumped = json.loads(out.model_dump_json())
    assert set(dumped.keys()) >= {"recommendations", "summary", "message", "suggestions", "meta"}
