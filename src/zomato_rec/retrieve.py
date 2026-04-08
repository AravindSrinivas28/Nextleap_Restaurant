"""
Phase 3: apply FilterSpec to the restaurant table → shortlist + LLM payloads.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from zomato_rec.config_loader import resolve_path_under_root
from zomato_rec.paths import find_project_root
from zomato_rec.preferences import FilterSpec
from zomato_rec.settings_models import AppSettings


class RestaurantRow(BaseModel):
    """One row after retrieval (full fields for API merge)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    city: str
    area: str | None = None
    raw_cuisines: str | None = None
    cuisines: list[str] = Field(default_factory=list)
    cost_for_two: float | None = None
    rating: float | None = None
    review_count: int = 0


class LLMRestaurantPayload(BaseModel):
    """Compact record sent to the LLM (Phase 4)."""

    id: str
    name: str
    city: str
    area: str | None = None
    cuisines: list[str] = Field(default_factory=list)
    cost_for_two: float | None = None
    rating: float | None = None
    review_count: int = 0


class RetrievalResult(BaseModel):
    restaurants: list[RestaurantRow]
    total_matched: int
    truncated: bool
    fallback_order_ids: list[str]
    suggestions: list[str] = Field(
        default_factory=list,
        description="Machine-readable hints when the shortlist is empty or very tight",
    )


def _coerce_cuisines_cell(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, list):
        return [str(x).lower() for x in value if x is not None and str(x).strip()]
    return []


def _series_to_restaurant_row(row: pd.Series) -> RestaurantRow:
    area = row.get("area")
    if area is not None and isinstance(area, float) and pd.isna(area):
        area = None
    elif area is not None:
        area = str(area) if str(area).strip() else None

    raw = row.get("raw_cuisines")
    if raw is not None and isinstance(raw, float) and pd.isna(raw):
        raw = None
    elif raw is not None:
        raw = str(raw)

    cost = row.get("cost_for_two")
    if cost is not None and isinstance(cost, float) and pd.isna(cost):
        cost = None
    elif cost is not None:
        cost = float(cost)

    rating = row.get("rating")
    if rating is not None and isinstance(rating, float) and pd.isna(rating):
        rating = None
    elif rating is not None:
        rating = float(rating)

    rc = row.get("review_count", 0)
    try:
        review_count = int(rc) if not (isinstance(rc, float) and pd.isna(rc)) else 0
    except (TypeError, ValueError):
        review_count = 0

    return RestaurantRow(
        id=str(row["id"]),
        name=str(row["name"]),
        city=str(row["city"]),
        area=area,
        raw_cuisines=raw,
        cuisines=_coerce_cuisines_cell(row.get("cuisines")),
        cost_for_two=cost,
        rating=rating,
        review_count=review_count,
    )


def load_restaurants_dataframe(
    settings: AppSettings,
    *,
    parquet_path: Path | None = None,
    root: Path | None = None,
) -> pd.DataFrame:
    """Load processed Parquet; raises FileNotFoundError with an actionable message if missing."""
    project_root = root or find_project_root()
    rel = settings.paths.processed_parquet_path
    path = parquet_path or resolve_path_under_root(rel, project_root)
    if not path.is_file():
        raise FileNotFoundError(
            f"Processed dataset not found at {path}. Run: python scripts/build_dataset.py"
        )
    return pd.read_parquet(path, engine="pyarrow")


def known_cities_lower(
    settings: AppSettings,
    *,
    parquet_path: Path | None = None,
    root: Path | None = None,
) -> set[str]:
    """Lowercase city set from Parquet (for Phase 2 warnings)."""
    df = load_restaurants_dataframe(settings, parquet_path=parquet_path, root=root)
    return set(df["city"].astype("string").str.strip().str.lower().dropna().unique())


def distinct_city_labels(
    settings: AppSettings,
    *,
    parquet_path: Path | None = None,
    root: Path | None = None,
) -> list[str]:
    """Sorted unique ``city`` values from Parquet (for UI location picklists)."""
    df = load_restaurants_dataframe(settings, parquet_path=parquet_path, root=root)
    col = df["city"].dropna().astype("string").str.strip()
    col = col[col.astype(str).str.len() > 0]
    return sorted({str(x) for x in col.unique().tolist()}, key=str.lower)


def apply_filters(df: pd.DataFrame, spec: FilterSpec) -> pd.DataFrame:
    """Vectorized FilterSpec application."""
    out = df
    if spec.city is not None and spec.city.strip():
        city_mask = out["city"].astype("string").str.strip().str.lower() == spec.city.strip().lower()
        out = out[city_mask]

    if spec.area_substring:
        sub = spec.area_substring.strip()
        if sub:
            area_s = out["area"].astype("string").fillna("")
            out = out[area_s.str.contains(sub, case=False, regex=False, na=False)]

    if spec.cost_min is not None and spec.cost_max is not None:
        c = out["cost_for_two"]
        out = out[c.notna() & (c >= spec.cost_min) & (c <= spec.cost_max)]

    if spec.min_rating is not None:
        r = out["rating"]
        if spec.exclude_null_rating_if_min_set:
            out = out[r.notna() & (r >= spec.min_rating)]
        else:
            out = out[r.isna() | (r >= spec.min_rating)]

    if spec.cuisine_tokens:
        required = {t.lower() for t in spec.cuisine_tokens if t.strip()}

        def intersects(cell: object) -> bool:
            tokens = set(_coerce_cuisines_cell(cell))
            return bool(tokens & required)

        mask = out["cuisines"].map(intersects)
        out = out[mask]

    return out.reset_index(drop=True)


def sort_pre_llm(df: pd.DataFrame) -> pd.DataFrame:
    """Rating desc (nulls last), review_count desc, name asc."""
    if df.empty:
        return df
    work = df.copy()
    work["_rating_sort"] = work["rating"]
    work["_rc_sort"] = work["review_count"].fillna(0)
    work["_name_sort"] = work["name"].astype(str)
    work = work.sort_values(
        by=["_rating_sort", "_rc_sort", "_name_sort"],
        ascending=[False, False, True],
        na_position="last",
    )
    return work.drop(columns=["_rating_sort", "_rc_sort", "_name_sort"]).reset_index(drop=True)


def _empty_suggestions(spec: FilterSpec) -> list[str]:
    sug: list[str] = [
        "relax_cuisine_or_try_other_types",
        "verify_city_spelling_or_alias",
    ]
    if spec.min_rating is not None:
        sug.append("lower_min_rating")
    if spec.area_substring:
        sug.append("widen_area_or_drop_area_filter")
    return sug


def retrieve_from_dataframe(
    df: pd.DataFrame,
    spec: FilterSpec,
    settings: AppSettings,
    *,
    max_shortlist: int | None = None,
) -> RetrievalResult:
    """Core retrieval against an in-memory frame (used by ``retrieve`` and tests)."""
    cap = max_shortlist if max_shortlist is not None else settings.retrieval.max_shortlist
    required_cols = {"id", "name", "city", "area", "cuisines", "cost_for_two", "rating", "review_count"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"DataFrame missing columns: {sorted(missing)}")

    filtered = apply_filters(df, spec)
    total = len(filtered)
    sorted_df = sort_pre_llm(filtered)
    capped = sorted_df.head(cap)
    truncated = total > len(capped)
    restaurants = [_series_to_restaurant_row(capped.iloc[i]) for i in range(len(capped))]
    ids = [r.id for r in restaurants]
    suggestions: list[str] = []
    if total == 0:
        suggestions = _empty_suggestions(spec)

    return RetrievalResult(
        restaurants=restaurants,
        total_matched=total,
        truncated=truncated,
        fallback_order_ids=ids,
        suggestions=suggestions,
    )


def retrieve(
    spec: FilterSpec,
    settings: AppSettings,
    *,
    parquet_path: Path | None = None,
    root: Path | None = None,
    max_shortlist: int | None = None,
) -> RetrievalResult:
    """
    Run FilterSpec against Parquet, cap to ``max_shortlist`` (default ``settings.retrieval``).
    """
    df = load_restaurants_dataframe(settings, parquet_path=parquet_path, root=root)
    return retrieve_from_dataframe(df, spec, settings, max_shortlist=max_shortlist)


def build_llm_payloads(restaurants: Sequence[RestaurantRow]) -> list[LLMRestaurantPayload]:
    """Project to token-efficient payloads for Phase 4."""
    return [
        LLMRestaurantPayload(
            id=r.id,
            name=r.name,
            city=r.city,
            area=r.area,
            cuisines=list(r.cuisines),
            cost_for_two=r.cost_for_two,
            rating=r.rating,
            review_count=r.review_count,
        )
        for r in restaurants
    ]


def retrieve_with_llm_payloads(
    spec: FilterSpec,
    settings: AppSettings,
    **kwargs: Any,
) -> tuple[RetrievalResult, list[LLMRestaurantPayload]]:
    """Convenience: retrieve + ``build_llm_payloads``."""
    res = retrieve(spec, settings, **kwargs)
    return res, build_llm_payloads(res.restaurants)
