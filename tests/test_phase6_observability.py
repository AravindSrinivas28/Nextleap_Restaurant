from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zomato_rec.app import app
from zomato_rec.observability import get_request_id, request_id_ctx
@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_x_request_id_generated_and_echoed(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert "x-request-id" in r.headers
    assert len(r.headers["x-request-id"]) >= 8


def test_x_request_id_client_provided_preserved(client: TestClient) -> None:
    rid = "phase6-test-abc-123"
    r = client.get("/health", headers={"X-Request-ID": rid})
    assert r.headers.get("x-request-id") == rid


def test_request_id_context_outside_http_is_none() -> None:
    assert get_request_id() is None
    token = request_id_ctx.set("manual")
    try:
        assert get_request_id() == "manual"
    finally:
        request_id_ctx.reset(token)


def test_recommend_with_fixture_parquet_no_network(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, fixture_parquet_path: Path
) -> None:
    """Integration: committed Parquet + API; LLM mocked via missing key → fallback path."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("DATA_PATH", str(fixture_parquet_path))

    r = client.post(
        "/api/v1/recommend",
        json={
            "location": "Delhi",
            "budget": "medium",
            "cuisines": ["Chinese"],
            "min_rating": 4.0,
        },
        headers={"X-Request-ID": "fixture-parquet-it"},
    )
    assert r.status_code == 200
    assert r.headers.get("x-request-id") == "fixture-parquet-it"
    data = r.json()
    assert data["meta"]["llm_fallback"] is True
    assert len(data["recommendations"]) >= 1
