"""
Phase 4 orchestration: preferences + retrieval → Groq → RecommendationItem list.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Callable

from zomato_rec.config_loader import ensure_llm_configured_for_runtime
from zomato_rec.llm.client import LLMError, call_groq_chat
from zomato_rec.observability import log_metrics
from zomato_rec.llm.merge import merge_recommendations
from zomato_rec.llm.parse import extract_json_object, parse_llm_response
from zomato_rec.llm.prompts import build_messages
from zomato_rec.llm.schema import LLMResponsePayload, RecommendResult
from zomato_rec.preferences import RetrievalContext, UserPreferences
from zomato_rec.retrieve import RetrievalResult, build_llm_payloads

if TYPE_CHECKING:
    from zomato_rec.settings_models import AppSettings

logger = logging.getLogger(__name__)

ChatFn = Callable[[list[dict[str, str]], "AppSettings"], str]


def recommend(
    prefs: UserPreferences,
    retrieval_context: RetrievalContext,
    retrieval_result: RetrievalResult,
    settings: "AppSettings",
    *,
    chat_fn: ChatFn | None = None,
) -> RecommendResult:
    """
    Rank shortlist with Groq (or ``chat_fn`` for tests), validate ids, merge rows.

    Empty retrieval → empty recommendations, ``llm_fallback=False``.

    On missing API key (production path), LLM errors, or invalid JSON → fill from
    ``fallback_order_ids`` with template explanations and ``llm_fallback=True``.

    When ``chat_fn`` is set, the Groq API key is not required (used for tests / dry-runs).
    """
    if not retrieval_result.restaurants:
        return RecommendResult(recommendations=[], summary=None, llm_fallback=False)

    rows_by_id = {r.id: r for r in retrieval_result.restaurants}
    top_k = min(settings.llm.top_k, len(retrieval_result.restaurants))
    payloads = [p.model_dump(mode="json") for p in build_llm_payloads(retrieval_result.restaurants)]
    messages = build_messages(
        prefs,
        retrieval_context,
        payloads,
        top_k=top_k,
        notes_max_chars=settings.llm.notes_max_chars,
    )

    llm_failed = False
    parsed: LLMResponsePayload | None = None

    llm_latency_ms: float | None = None
    llm_prompt_tokens: int | None = None
    llm_completion_tokens: int | None = None

    if chat_fn is not None:
        try:
            t0 = time.perf_counter()
            raw = chat_fn(messages, settings)
            llm_latency_ms = (time.perf_counter() - t0) * 1000.0
            data = extract_json_object(raw)
            parsed = parse_llm_response(data)
            if parsed is None:
                llm_failed = True
        except Exception as e:
            logger.warning("chat_fn failed: %s", e)
            llm_failed = True
    else:
        try:
            ensure_llm_configured_for_runtime(settings)
        except RuntimeError as e:
            logger.warning("%s", e)
            llm_failed = True
        else:
            try:
                completion = call_groq_chat(messages, settings)
                llm_latency_ms = completion.latency_ms
                llm_prompt_tokens = completion.prompt_tokens
                llm_completion_tokens = completion.completion_tokens
                data = extract_json_object(completion.content)
                parsed = parse_llm_response(data)
                if parsed is None:
                    llm_failed = True
            except LLMError as e:
                logger.warning("LLM call failed: %s", e)
                llm_failed = True
            except Exception as e:
                logger.warning("Unexpected LLM error: %s", e)
                llm_failed = True

    if parsed is None:
        parsed = LLMResponsePayload()

    items, summary, fb = merge_recommendations(
        parsed,
        retrieval_result.fallback_order_ids,
        rows_by_id,
        top_k,
        prefs,
        llm_failed=llm_failed,
    )
    metrics: dict[str, object] = {"llm.fallback": fb}
    if llm_latency_ms is not None:
        metrics["llm.latency_ms"] = round(llm_latency_ms, 2)
    if llm_prompt_tokens is not None:
        metrics["llm.prompt_tokens"] = llm_prompt_tokens
    if llm_completion_tokens is not None:
        metrics["llm.completion_tokens"] = llm_completion_tokens
    log_metrics(logger, **metrics)
    return RecommendResult(recommendations=items, summary=summary, llm_fallback=fb)
