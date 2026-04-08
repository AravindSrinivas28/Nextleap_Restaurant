from __future__ import annotations

from zomato_rec.llm.merge import merge_recommendations
from zomato_rec.llm.schema import LLMResponsePayload, RankedEntry
from zomato_rec.preferences import UserPreferences
from zomato_rec.retrieve import RestaurantRow


def _rows() -> dict[str, RestaurantRow]:
    return {
        "r1": RestaurantRow(
            id="r1",
            name="A",
            city="Delhi",
            cuisines=["italian"],
            cost_for_two=800.0,
            rating=4.2,
            review_count=10,
        ),
        "r2": RestaurantRow(
            id="r2",
            name="B",
            city="Delhi",
            cuisines=["chinese"],
            cost_for_two=600.0,
            rating=4.0,
            review_count=5,
        ),
    }


def test_merge_prefers_llm_order() -> None:
    parsed = LLMResponsePayload(
        summary="Good picks",
        ranked=[
            RankedEntry(id="r2", explanation="Nice Chinese"),
            RankedEntry(id="r1", explanation="Italian gem"),
        ],
    )
    items, summary, fb = merge_recommendations(
        parsed,
        ["r1", "r2"],
        _rows(),
        top_k=2,
        prefs=UserPreferences(location="Delhi", budget="medium"),
        llm_failed=False,
    )
    assert fb is False
    assert summary == "Good picks"
    assert [i.id for i in items] == ["r2", "r1"]
    assert items[0].explanation == "Nice Chinese"


def test_merge_fallback_fills_from_shortlist() -> None:
    parsed = LLMResponsePayload(ranked=[RankedEntry(id="ghost", explanation="x")])
    items, _, fb = merge_recommendations(
        parsed,
        ["r1", "r2"],
        _rows(),
        top_k=2,
        prefs=UserPreferences(location="Delhi", budget="low"),
        llm_failed=False,
    )
    assert fb is True
    assert [i.id for i in items] == ["r1", "r2"]


def test_merge_llm_failed_uses_fallback_only() -> None:
    items, summary, fb = merge_recommendations(
        None,
        ["r2", "r1"],
        _rows(),
        top_k=1,
        prefs=UserPreferences(location="Delhi", budget="high"),
        llm_failed=True,
    )
    assert fb is True
    assert len(items) == 1
    assert items[0].id == "r2"
    assert summary is None
    assert "budget band" in items[0].explanation.lower()
