"""Phase 4: Groq LLM ranking, parsing, and merge."""

from zomato_rec.llm.client import (
    ChatCompletionResult,
    LLMBadResponse,
    LLMError,
    LLMRateLimit,
    LLMTimeout,
    call_groq_chat,
)
from zomato_rec.llm.merge import merge_recommendations, template_explanation
from zomato_rec.llm.parse import extract_json_object, parse_llm_response
from zomato_rec.llm.prompts import build_messages
from zomato_rec.llm.schema import LLMResponsePayload, RankedEntry, RecommendationItem, RecommendResult

__all__ = [
    "ChatCompletionResult",
    "LLMBadResponse",
    "LLMError",
    "LLMResponsePayload",
    "LLMRateLimit",
    "LLMTimeout",
    "RankedEntry",
    "RecommendationItem",
    "RecommendResult",
    "build_messages",
    "call_groq_chat",
    "extract_json_object",
    "merge_recommendations",
    "parse_llm_response",
    "template_explanation",
]
