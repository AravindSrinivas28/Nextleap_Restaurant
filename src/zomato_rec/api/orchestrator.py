"""Phase 2 → 3 → 4 pipeline for the HTTP layer."""

from __future__ import annotations

import logging
import time

from zomato_rec.api.schemas import (
    RecommendationOut,
    RecommendAPIResponse,
    RecommendMeta,
    RecommendRequest,
)
from zomato_rec.observability import log_metrics
from zomato_rec.preferences import RetrievalContext, UserPreferences, normalize_preferences
from zomato_rec.recommend import recommend
from zomato_rec.retrieve import known_cities_lower, retrieve

logger = logging.getLogger(__name__)


class DataUnavailableError(Exception):
    """Processed dataset missing or unreadable."""


def run_recommendation(req: RecommendRequest, settings) -> RecommendAPIResponse:
    prefs = UserPreferences(
        location=req.location,
        budget=req.budget,
        cuisines=req.cuisines,
        min_rating=req.min_rating,
        notes=req.notes,
    )
    t_retrieval = time.perf_counter()
    try:
        known = known_cities_lower(settings)
    except FileNotFoundError as e:
        raise DataUnavailableError(str(e)) from e

    nr = normalize_preferences(prefs, settings, known_cities=known)

    try:
        res = retrieve(nr.filter_spec, settings)
    except FileNotFoundError as e:
        raise DataUnavailableError(str(e)) from e

    retrieval_ms = (time.perf_counter() - t_retrieval) * 1000.0
    log_metrics(
        logger,
        **{
            "retrieval.total_matched": res.total_matched,
            "retrieval.latency_ms": round(retrieval_ms, 2),
        },
    )

    if not res.restaurants:
        return RecommendAPIResponse(
            recommendations=[],
            summary=None,
            message="No restaurants matched these filters. Try relaxing cuisine, rating, or location.",
            suggestions=list(res.suggestions),
            meta=RecommendMeta(
                total_matched=0,
                truncated=False,
                llm_fallback=False,
                warnings=list(nr.warnings),
            ),
        )

    rec = recommend(prefs, nr.retrieval_context, res, settings)

    items = [
        RecommendationOut(
            id=r.id,
            name=r.name,
            cuisines=r.cuisines,
            rating=r.rating,
            estimated_cost=r.estimated_cost,
            rank=r.rank,
            explanation=r.explanation,
        )
        for r in rec.recommendations
    ]

    return RecommendAPIResponse(
        recommendations=items,
        summary=rec.summary,
        message=None,
        suggestions=[],
        meta=RecommendMeta(
            total_matched=res.total_matched,
            truncated=res.truncated,
            llm_fallback=rec.llm_fallback,
            warnings=list(nr.warnings),
        ),
    )
