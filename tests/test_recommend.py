from __future__ import annotations

import pytest

from zomato_rec.config_loader import load_app_settings
from zomato_rec.paths import find_project_root
from zomato_rec.preferences import RetrievalContext, UserPreferences
from zomato_rec.recommend import recommend
from zomato_rec.retrieve import RestaurantRow, RetrievalResult


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> object:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return load_app_settings(find_project_root())


def _two_restaurants() -> RetrievalResult:
    r1 = RestaurantRow(
        id="id1",
        name="Rest One",
        city="Delhi",
        area="CP",
        cuisines=["italian"],
        cost_for_two=700.0,
        rating=4.5,
        review_count=20,
    )
    r2 = RestaurantRow(
        id="id2",
        name="Rest Two",
        city="Delhi",
        area="GK",
        cuisines=["chinese"],
        cost_for_two=900.0,
        rating=4.2,
        review_count=15,
    )
    return RetrievalResult(
        restaurants=[r1, r2],
        total_matched=2,
        truncated=False,
        fallback_order_ids=["id1", "id2"],
        suggestions=[],
    )


def test_recommend_empty_retrieval(settings: object) -> None:
    empty = RetrievalResult(
        restaurants=[],
        total_matched=0,
        truncated=False,
        fallback_order_ids=[],
        suggestions=["x"],
    )
    out = recommend(
        UserPreferences(location="Delhi", budget="medium"),
        RetrievalContext(),
        empty,
        settings,
        chat_fn=lambda m, s: "should-not-run",
    )
    assert out.recommendations == []
    assert out.llm_fallback is False


def test_recommend_mock_llm_success(settings: object) -> None:
    def chat_fn(messages: list, s: object) -> str:
        return (
            '{"summary": "Italian and Chinese in Delhi", '
            '"ranked": [{"id": "id2", "explanation": "Great for spice lovers."}, '
            '{"id": "id1", "explanation": "Solid pasta."}]}'
        )

    out = recommend(
        UserPreferences(location="Delhi", budget="medium", cuisines=["Italian"]),
        RetrievalContext(notes="quiet dinner"),
        _two_restaurants(),
        settings,
        chat_fn=chat_fn,
    )
    assert out.llm_fallback is False
    assert out.summary == "Italian and Chinese in Delhi"
    assert [r.id for r in out.recommendations] == ["id2", "id1"]
    assert "spice" in out.recommendations[0].explanation.lower()


def test_recommend_mock_llm_invalid_json_fallback(settings: object) -> None:
    out = recommend(
        UserPreferences(location="Delhi", budget="medium"),
        RetrievalContext(),
        _two_restaurants(),
        settings,
        chat_fn=lambda m, s: "not json {{{",
    )
    assert out.llm_fallback is True
    assert len(out.recommendations) == 2
    assert [r.id for r in out.recommendations] == ["id1", "id2"]


def test_recommend_skips_api_without_key_uses_chat_fn(settings: object) -> None:
    """Without API key, real path would fail; explicit chat_fn still works."""
    out = recommend(
        UserPreferences(location="Delhi", budget="low"),
        RetrievalContext(),
        _two_restaurants(),
        settings,
        chat_fn=lambda m, s: '{"summary": null, "ranked": []}',
    )
    assert out.llm_fallback is True
    assert len(out.recommendations) == 2
