"""Validate LLM ids against shortlist and merge into RecommendationItem rows."""

from __future__ import annotations

from zomato_rec.llm.schema import LLMResponsePayload, RankedEntry, RecommendationItem
from zomato_rec.preferences import UserPreferences
from zomato_rec.retrieve import RestaurantRow


def template_explanation(row: RestaurantRow, prefs: UserPreferences) -> str:
    """Fallback copy when the model omits or invalidates an explanation."""
    cost = row.cost_for_two
    cost_part = f"About ₹{int(cost)} for two." if cost is not None else "Cost not listed."
    rate = row.rating
    rate_part = f"Rated {rate:.1f}/5." if rate is not None else "No rating listed."
    cuisines = ", ".join(row.cuisines[:6]) if row.cuisines else "varied cuisines"
    budget = prefs.budget
    return (
        f"{rate_part} {cost_part} Matches your {budget} budget band. "
        f"Cuisine tags include: {cuisines}."
    )


def merge_recommendations(
    parsed: LLMResponsePayload | None,
    fallback_order_ids: list[str],
    rows_by_id: dict[str, RestaurantRow],
    top_k: int,
    prefs: UserPreferences,
    *,
    llm_failed: bool,
) -> tuple[list[RecommendationItem], str | None, bool]:
    """
    Build ordered recommendations: prefer LLM order + explanations; fill from fallback.

    Returns (items, summary, llm_fallback) where llm_fallback is True if the model
    was not used successfully for ranking (API/parse failure or no valid ranked ids).
    """
    allowed = set(rows_by_id.keys())
    summary: str | None = parsed.summary.strip() if parsed and parsed.summary else None

    ranked: list[RankedEntry] = list(parsed.ranked) if parsed else []
    seen: set[str] = set()
    ordered_ids: list[str] = []
    explanations: dict[str, str] = {}

    for entry in ranked:
        rid = entry.id.strip()
        if rid not in allowed or rid in seen:
            continue
        seen.add(rid)
        ordered_ids.append(rid)
        exp = (entry.explanation or "").strip()
        explanations[rid] = exp if exp else template_explanation(rows_by_id[rid], prefs)
        if len(ordered_ids) >= top_k:
            break

    for fid in fallback_order_ids:
        if len(ordered_ids) >= top_k:
            break
        if fid in allowed and fid not in seen:
            seen.add(fid)
            ordered_ids.append(fid)
            explanations[fid] = template_explanation(rows_by_id[fid], prefs)

    valid_llm_ids = [e.id.strip() for e in ranked if e.id.strip() in allowed]
    had_llm_ranking = (not llm_failed) and bool(valid_llm_ids)
    effective_fallback = not had_llm_ranking

    items: list[RecommendationItem] = []
    for i, rid in enumerate(ordered_ids[:top_k], start=1):
        row = rows_by_id[rid]
        items.append(
            RecommendationItem(
                id=row.id,
                name=row.name,
                cuisines=list(row.cuisines),
                rating=row.rating,
                estimated_cost=row.cost_for_two,
                rank=i,
                explanation=explanations.get(rid, template_explanation(row, prefs)),
            )
        )

    return items, summary, effective_fallback
