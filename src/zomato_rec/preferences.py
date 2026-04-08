"""
Phase 2: normalize UserPreferences -> FilterSpec + RetrievalContext (deterministic).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from zomato_rec.norm_config import load_city_aliases, load_cuisine_synonyms, load_metro_umbrellas
from zomato_rec.settings_models import AppSettings

BudgetLevel = Literal["low", "medium", "high"]


class UserPreferences(BaseModel):
    """API / form boundary (Phase 5)."""

    location: str = Field(description="City or 'City | Area' / 'City, Area'")
    budget: BudgetLevel
    cuisines: list[str] = Field(default_factory=list)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    notes: str | None = None

    @field_validator("location", mode="before")
    @classmethod
    def strip_location(cls, v: object) -> str:
        if v is None:
            raise ValueError("location is required")
        s = str(v).strip()
        if not s:
            raise ValueError("location cannot be empty")
        return s

    @field_validator("cuisines", mode="before")
    @classmethod
    def strip_cuisines(cls, v: object) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise TypeError("cuisines must be a list of strings")
        out: list[str] = []
        for item in v:
            if item is None:
                continue
            s = str(item).strip()
            if s:
                out.append(s)
        return out

    @field_validator("notes", mode="before")
    @classmethod
    def empty_notes_none(cls, v: object) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        return s if s else None


class FilterSpec(BaseModel):
    """Deterministic predicates for Phase 3 retrieval."""

    city: str | None = None
    area_substring: str | None = None
    cost_min: float | None = None
    cost_max: float | None = None
    cuisine_tokens: list[str] = Field(
        default_factory=list,
        description="Flattened OR-set: match restaurant if any token intersects cuisines list",
    )
    min_rating: float | None = None
    exclude_null_rating_if_min_set: bool = False


class RetrievalContext(BaseModel):
    """Passed to Phase 4 LLM (notes only; no structural filter by default)."""

    notes: str | None = None


class NormalizeResult(BaseModel):
    filter_spec: FilterSpec
    retrieval_context: RetrievalContext
    warnings: list[str] = Field(default_factory=list)


def _parse_location(raw: str) -> tuple[str, str | None]:
    """
    Split location into city + optional area.
    Supports 'City | Area' or 'City, Area' (comma split only when two non-empty parts).
    """
    s = raw.strip()
    if "|" in s:
        parts = [p.strip() for p in s.split("|", 1)]
        city_part = parts[0]
        area_part = parts[1].strip() if len(parts) > 1 else ""
        return city_part, area_part or None
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            return parts[0], parts[1]
    return s, None


def _canonicalize_city(city_raw: str, aliases: dict[str, str]) -> str:
    key = city_raw.strip().lower()
    if not key:
        return city_raw.strip()
    if key in aliases:
        return aliases[key]
    return city_raw.strip().title()


def _expand_cuisine_token(token: str, synonyms: dict[str, list[str]]) -> set[str]:
    """Map one user cuisine selection to a set of lowercase tokens (OR within this pick)."""
    t = token.strip().lower()
    if not t:
        return set()
    if t in synonyms:
        return {t} | set(synonyms[t])
    for key, vals in synonyms.items():
        vals_l = {v.lower() for v in vals}
        if t == key or t in vals_l:
            return {key} | vals_l
    return {t}


def _expand_all_cuisine_tokens(user_cuisines: list[str], synonyms: dict[str, list[str]]) -> list[str]:
    """Union of expansions across user picks (OR across picks for Phase 3)."""
    acc: set[str] = set()
    for u in user_cuisines:
        acc |= _expand_cuisine_token(u, synonyms)
    return sorted(acc)


def _resolve_budget(budget: BudgetLevel, settings: AppSettings) -> tuple[float, float]:
    bands = settings.budget_bands
    if budget == "low":
        r = bands.low
    elif budget == "medium":
        r = bands.medium
    else:
        r = bands.high
    return r.min, r.max


def normalize_preferences(
    prefs: UserPreferences,
    settings: AppSettings,
    *,
    city_aliases: dict[str, str] | None = None,
    cuisine_synonyms: dict[str, list[str]] | None = None,
    known_cities: set[str] | None = None,
    root: Path | None = None,
) -> NormalizeResult:
    """
    Build FilterSpec + RetrievalContext + warnings.

    known_cities: optional lowercase set from dataset; if set and city not present, emits warning.
    """

    aliases = city_aliases if city_aliases is not None else load_city_aliases(root)
    synonyms = cuisine_synonyms if cuisine_synonyms is not None else load_cuisine_synonyms(root)

    warnings: list[str] = []

    city_raw, area_raw = _parse_location(prefs.location)
    if not city_raw.strip():
        raise ValueError("location must include a non-empty city")

    city = _canonicalize_city(city_raw, aliases)
    area_substring = area_raw.strip() if area_raw else None
    if area_substring == "":
        area_substring = None

    umbrellas = load_metro_umbrellas(root)
    city_l = city.strip().lower()
    filter_city: str | None = city

    if known_cities is not None and city_l not in known_cities:
        if city_l in umbrellas:
            filter_city = None
            warnings.append(
                "Your search looks like a metro name. This dataset lists neighborhoods as "
                '"city" (e.g. Indiranagar, Koramangala). Showing matches across all areas; '
                "add a neighborhood after a comma for a tighter search."
            )
        else:
            warnings.append(
                f'Limited or no data may exist for city "{city}" in the current dataset; '
                "double-check spelling or aliases in config/city_aliases.yaml."
            )

    cost_min, cost_max = _resolve_budget(prefs.budget, settings)

    cuisine_tokens = _expand_all_cuisine_tokens(prefs.cuisines, synonyms)

    min_rating = prefs.min_rating
    exclude_null = min_rating is not None

    fs = FilterSpec(
        city=filter_city,
        area_substring=area_substring,
        cost_min=cost_min,
        cost_max=cost_max,
        cuisine_tokens=cuisine_tokens,
        min_rating=min_rating,
        exclude_null_rating_if_min_set=exclude_null,
    )

    rc = RetrievalContext(notes=prefs.notes)

    _maybe_warn_contradictory(prefs, fs, warnings)

    return NormalizeResult(filter_spec=fs, retrieval_context=rc, warnings=warnings)


def _maybe_warn_contradictory(prefs: UserPreferences, fs: FilterSpec, warnings: list[str]) -> None:
    """Heuristic warnings (e.g. extreme min_rating)."""
    if prefs.min_rating is not None and prefs.min_rating >= 4.8:
        warnings.append("Very high minimum rating may return few or no restaurants.")
