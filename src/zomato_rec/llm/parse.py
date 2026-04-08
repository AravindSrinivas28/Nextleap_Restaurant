"""Extract and validate JSON from model output."""

from __future__ import annotations

import json
import re
from typing import Any

from zomato_rec.llm.schema import LLMResponsePayload


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Parse first JSON object from model text; strip ``` fences if present."""
    raw = text.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            return None
    return None


def parse_llm_response(data: dict[str, Any] | None) -> LLMResponsePayload | None:
    if not data:
        return None
    try:
        return LLMResponsePayload.model_validate(data)
    except Exception:
        return None
