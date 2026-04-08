"""Groq via OpenAI-compatible Chat Completions."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from zomato_rec.settings_models import AppSettings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatCompletionResult:
    """Raw model output plus latency and usage when the provider returns it."""

    content: str
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMError(Exception):
    """Base LLM failure."""


class LLMTimeout(LLMError):
    """Request timed out."""


class LLMRateLimit(LLMError):
    """Rate limited by provider."""


class LLMBadResponse(LLMError):
    """Unexpected API response."""


def call_groq_chat(
    messages: list[dict[str, str]],
    settings: "AppSettings",
) -> ChatCompletionResult:
    """
    Call Groq chat completions; retry on transient errors up to ``settings.llm.max_retries``.

    Raises:
        LLMTimeout, LLMRateLimit, LLMBadResponse, LLMError: On failure after retries.
        RuntimeError: If API key missing.
    """
    from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError

    if not settings.llm.api_key:
        raise RuntimeError("LLM API key missing")
    base = settings.llm.base_url or "https://api.groq.com/openai/v1"

    client = OpenAI(api_key=settings.llm.api_key, base_url=base, timeout=settings.llm.timeout_sec)
    attempts = settings.llm.max_retries + 1
    last_exc: Exception | None = None

    for attempt in range(attempts):
        try:
            t0 = time.perf_counter()
            resp = client.chat.completions.create(
                model=settings.llm.model,
                messages=messages,
                temperature=settings.llm.temperature,
                max_tokens=settings.llm.max_output_tokens,
            )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            choice = resp.choices[0] if resp.choices else None
            if not choice or not choice.message or choice.message.content is None:
                raise LLMBadResponse("Empty completion content")
            usage = getattr(resp, "usage", None)
            pt = int(usage.prompt_tokens) if usage and usage.prompt_tokens is not None else None
            ct = int(usage.completion_tokens) if usage and usage.completion_tokens is not None else None
            return ChatCompletionResult(
                content=choice.message.content.strip(),
                latency_ms=latency_ms,
                prompt_tokens=pt,
                completion_tokens=ct,
            )
        except APITimeoutError as e:
            last_exc = LLMTimeout(str(e))
            last_exc.__cause__ = e
            logger.warning("LLM timeout attempt %s/%s", attempt + 1, attempts)
        except APIConnectionError as e:
            last_exc = LLMError(str(e))
            last_exc.__cause__ = e
            logger.warning("LLM connection error attempt %s/%s", attempt + 1, attempts)
        except RateLimitError as e:
            last_exc = LLMRateLimit(str(e))
            last_exc.__cause__ = e
            logger.warning("LLM rate limit attempt %s/%s", attempt + 1, attempts)
        except APIStatusError as e:
            code = getattr(e, "status_code", None)
            if code in (429, 500, 502, 503, 504):
                last_exc = LLMRateLimit(str(e)) if code == 429 else LLMError(str(e))
                last_exc.__cause__ = e
                logger.warning("LLM HTTP %s attempt %s/%s", code, attempt + 1, attempts)
            else:
                raise LLMBadResponse(str(e)) from e
        except LLMBadResponse:
            raise
        except Exception as e:
            raise LLMBadResponse(str(e)) from e

        if attempt + 1 < attempts:
            time.sleep(min(2.0 * (2**attempt), 8.0))

    if last_exc is not None:
        raise last_exc
    raise LLMError("LLM call failed with no exception detail")


ChatFn = Callable[[list[dict[str, str]], "AppSettings"], str]
