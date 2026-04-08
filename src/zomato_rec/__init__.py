"""Zomato-style restaurant recommendation service (phased implementation)."""

from zomato_rec.preferences import (
    FilterSpec,
    NormalizeResult,
    RetrievalContext,
    UserPreferences,
    normalize_preferences,
)
from zomato_rec.llm.schema import RecommendationItem, RecommendResult
from zomato_rec.recommend import recommend
from zomato_rec.retrieve import (
    LLMRestaurantPayload,
    RestaurantRow,
    RetrievalResult,
    build_llm_payloads,
    known_cities_lower,
    retrieve,
    retrieve_from_dataframe,
    retrieve_with_llm_payloads,
)

__version__ = "0.1.0"

__all__ = [
    "FilterSpec",
    "LLMRestaurantPayload",
    "NormalizeResult",
    "RecommendationItem",
    "RecommendResult",
    "RestaurantRow",
    "RetrievalContext",
    "RetrievalResult",
    "UserPreferences",
    "build_llm_payloads",
    "known_cities_lower",
    "normalize_preferences",
    "recommend",
    "retrieve",
    "retrieve_from_dataframe",
    "retrieve_with_llm_payloads",
    "__version__",
]
