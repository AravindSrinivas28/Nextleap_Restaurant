from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _is_empty_cuisines(x: Any) -> bool:
    if isinstance(x, list):
        return len(x) == 0
    try:
        return bool(pd.isna(x))
    except (TypeError, ValueError):
        return True


def _null_rates(df: pd.DataFrame) -> dict[str, float]:
    out: dict[str, float] = {}
    for col in df.columns:
        s = df[col]
        if col == "cuisines":
            nullish = s.map(_is_empty_cuisines)
            out[col] = float(nullish.mean())
        else:
            out[col] = float(s.isna().mean())
    return out


def _hist_numeric(series: pd.Series, bins: int = 10) -> dict[str, Any]:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return {"bins": [], "counts": []}
    counts, bin_edges = np.histogram(s, bins=bins)
    bins_str = [f"{bin_edges[i]:.2f}-{bin_edges[i + 1]:.2f}" for i in range(len(bin_edges) - 1)]
    return {"bins": bins_str, "counts": [int(c) for c in counts]}


def build_profile(
    df: pd.DataFrame,
    row_counts: dict[str, int],
    *,
    sample_n: int = 5,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Build a JSON-serializable QA profile."""
    profile: dict[str, Any] = {
        "row_counts": row_counts,
        "null_rates": _null_rates(df),
        "top_cities": [],
        "rating_histogram": _hist_numeric(df["rating"], bins=10) if "rating" in df.columns else {},
        "cost_histogram": _hist_numeric(df["cost_for_two"], bins=10) if "cost_for_two" in df.columns else {},
        "sample_rows": [],
    }
    if "city" in df.columns:
        vc = df["city"].value_counts().head(20)
        profile["top_cities"] = [{"city": str(k), "count": int(v)} for k, v in vc.items()]

    if len(df) > 0:
        sample = df.sample(n=min(sample_n, len(df)), random_state=random_seed)
        for _, row in sample.iterrows():
            cuisines = row.get("cuisines")
            if isinstance(cuisines, list):
                cuisines_json = cuisines
            else:
                cuisines_json = []
            profile["sample_rows"].append(
                {
                    "id": row.get("id"),
                    "name": row.get("name"),
                    "city": row.get("city"),
                    "area": None if pd.isna(row.get("area")) else row.get("area"),
                    "rating": None if pd.isna(row.get("rating")) else float(row["rating"]),
                    "cost_for_two": None if pd.isna(row.get("cost_for_two")) else float(row["cost_for_two"]),
                    "cuisines": cuisines_json[:8],
                }
            )

    return profile


def write_profile(path: Path, profile: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, default=_json_default)


def _json_default(o: Any) -> Any:
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")
