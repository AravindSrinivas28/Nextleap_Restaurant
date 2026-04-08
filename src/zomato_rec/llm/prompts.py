"""Build chat messages for Groq (OpenAI-compatible) API."""

from __future__ import annotations

import json
from typing import Any

from zomato_rec.preferences import RetrievalContext, UserPreferences


def build_system_message(top_k: int) -> str:
    return (
        "You are a restaurant recommendation assistant for Indian cities using structured Zomato-style data.\n"
        "Rules:\n"
        "- Use ONLY restaurants from the JSON array provided in the user message. Never invent names or ids.\n"
        "- Output a single JSON object with keys \"summary\" (short string) and \"ranked\" (array).\n"
        "- Each \"ranked\" item must be {\"id\": \"...\", \"explanation\": \"...\"} with id copied exactly from the input.\n"
        f"- Order \"ranked\" from best match to least. Include at most {top_k} items.\n"
        "- Explanations: one or two sentences, grounded in rating, cost, cuisines, and user preferences.\n"
        "- No markdown code fences. No text before or after the JSON object."
    )


def _truncate_notes(notes: str | None, max_chars: int) -> str | None:
    if not notes:
        return None
    s = notes.strip()
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 1].rstrip() + "…"


def build_user_message(
    prefs: UserPreferences,
    retrieval_context: RetrievalContext,
    restaurant_payloads: list[dict[str, Any]],
    *,
    notes_max_chars: int,
) -> str:
    notes = _truncate_notes(retrieval_context.notes, notes_max_chars)
    header = {
        "user_preferences": {
            "location": prefs.location,
            "budget": prefs.budget,
            "cuisines": prefs.cuisines,
            "min_rating": prefs.min_rating,
            "notes": notes,
        },
        "restaurants": restaurant_payloads,
    }
    return json.dumps(header, ensure_ascii=False, indent=2)


def build_messages(
    prefs: UserPreferences,
    retrieval_context: RetrievalContext,
    restaurant_payloads: list[dict[str, Any]],
    *,
    top_k: int,
    notes_max_chars: int,
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": build_system_message(top_k)},
        {
            "role": "user",
            "content": build_user_message(
                prefs,
                retrieval_context,
                restaurant_payloads,
                notes_max_chars=notes_max_chars,
            ),
        },
    ]
