"""Optional weak automated signal from ARCHITECTURE.md §6.6."""

from __future__ import annotations

import pytest

from zomato_rec.config_loader import load_app_settings
from zomato_rec.paths import find_project_root
from zomato_rec.preferences import RetrievalContext, UserPreferences
from zomato_rec.recommend import recommend
from zomato_rec.retrieve import RestaurantRow, RetrievalResult


@pytest.fixture
def settings_no_live_llm(monkeypatch: pytest.MonkeyPatch) -> object:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return load_app_settings(find_project_root())


def _one_italian_row() -> RetrievalResult:
    r = RestaurantRow(
        id="id1",
        name="Pasta House",
        city="Delhi",
        area="CP",
        cuisines=["italian"],
        cost_for_two=900.0,
        rating=4.5,
        review_count=40,
    )
    return RetrievalResult(
        restaurants=[r],
        total_matched=1,
        truncated=False,
        fallback_order_ids=["id1"],
        suggestions=[],
    )


def test_explanation_mentions_user_cuisine_when_llm_succeeds(settings_no_live_llm: object) -> None:
    """Coarse check: LLM explanation should reference the requested cuisine when parse succeeds."""

    def chat_fn(messages: list, s: object) -> str:
        return (
            '{"summary": "Italian in Delhi", '
            '"ranked": [{"id": "id1", "explanation": "Strong Italian menu matching your request."}]}'
        )

    out = recommend(
        UserPreferences(location="Delhi", budget="medium", cuisines=["Italian"]),
        RetrievalContext(),
        _one_italian_row(),
        settings_no_live_llm,
        chat_fn=chat_fn,
    )
    assert out.llm_fallback is False
    assert out.recommendations
    expl = out.recommendations[0].explanation.lower()
    assert "italian" in expl
