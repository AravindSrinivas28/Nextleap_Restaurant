"""Phase 6: request correlation and structured metrics for logs."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    return request_id_ctx.get()


def log_metrics(logger: logging.Logger, **metrics: Any) -> None:
    """
    Emit one JSON object per line (easy to grep / ship to a log aggregator).

    Field names follow docs/ARCHITECTURE.md Phase 6 (e.g. ``retrieval.total_matched``).
    """
    payload: dict[str, Any] = dict(metrics)
    rid = get_request_id()
    if rid is not None:
        payload.setdefault("request_id", rid)
    logger.info("%s", json.dumps(payload, default=str, sort_keys=True))


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Accept or generate ``X-Request-ID``; echo on the response; set context for logs."""

    async def dispatch(self, request, call_next):  # type: ignore[no-untyped-def]
        raw = request.headers.get("x-request-id")
        rid = raw.strip() if raw and str(raw).strip() else str(uuid4())
        token = request_id_ctx.set(rid)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            request_id_ctx.reset(token)
