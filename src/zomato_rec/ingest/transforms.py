from __future__ import annotations

import hashlib
import logging
import pandas as pd

from zomato_rec.ingest.parse_utils import parse_cost, parse_rating, split_cuisines

logger = logging.getLogger(__name__)


def apply_column_rename(df: pd.DataFrame, source_to_target: dict[str, str]) -> pd.DataFrame:
    """Rename hub columns to internal names; fail if any source column is missing."""
    missing = [c for c in source_to_target if c not in df.columns]
    if missing:
        raise ValueError(
            "Dataset is missing expected columns (update config/column_map.yaml): " + ", ".join(missing)
        )
    rename = {src: tgt for src, tgt in source_to_target.items()}
    out = df.rename(columns=rename)
    return out[[rename[s] for s in source_to_target]]


def _strip_null_empty(series: pd.Series) -> pd.Series:
    s = series.astype("string")
    s = s.str.strip()
    s = s.replace("", pd.NA)
    return s


def clean_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """
    Trim strings, parse rating/cost, derive cuisines list, drop rows without name/city.

    Returns (cleaned_df, rows_dropped).
    """
    before = len(df)
    out = df.copy()
    for col in ("name", "city", "area", "raw_cuisines"):
        if col in out.columns:
            out[col] = _strip_null_empty(out[col])

    out = out[out["name"].notna() & out["city"].notna()]
    out = out.copy()
    out["rating"] = out["rate_raw"].map(parse_rating)
    out["cost_for_two"] = out["approx_cost_raw"].map(parse_cost)
    out["cuisines"] = out["raw_cuisines"].map(split_cuisines)
    out = out.drop(columns=["rate_raw", "approx_cost_raw"], errors="ignore")

    if "review_count" in out.columns:
        out["review_count"] = pd.to_numeric(out["review_count"], errors="coerce").fillna(0).astype("int64")

    dropped = before - len(out)
    if dropped:
        logger.info("Dropped %s rows with missing name or city", dropped)
    return out, dropped


def stable_restaurant_id(name: str, city: str, cost: float | None, area: str | None) -> str:
    """Deterministic id from key fields (hex digest, short)."""
    cost_part = "" if cost is None or (isinstance(cost, float) and pd.isna(cost)) else str(int(cost))
    area_part = "" if area is None or (isinstance(area, float) and pd.isna(area)) else str(area)
    key = f"{name}|{city}|{cost_part}|{area_part}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def add_ids(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    ids: list[str] = []
    for row in zip(
        out["name"],
        out["city"],
        out["cost_for_two"],
        out["area"],
        strict=True,
    ):
        n, ci, ct, ar = row
        cost = float(ct) if pd.notna(ct) else None
        area = str(ar) if pd.notna(ar) else None
        ids.append(stable_restaurant_id(str(n), str(ci), cost, area))
    out["id"] = ids
    cols = ["id"] + [c for c in out.columns if c != "id"]
    return out[cols]


def dedupe_by_name_city_cost(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """
    Same name + city + cost_for_two: keep row with highest review_count, then rating.
    """
    before = len(df)
    if before == 0:
        return df, 0
    work = df.copy()
    work["_rc"] = work["review_count"]
    work["_rt"] = work["rating"]
    work = work.sort_values(by=["name", "city", "cost_for_two", "_rc", "_rt"], ascending=[True, True, True, False, False])
    work = work.drop_duplicates(subset=["name", "city", "cost_for_two"], keep="first")
    work = work.drop(columns=["_rc", "_rt"])
    removed = before - len(work)
    if removed:
        logger.info("Removed %s duplicate rows (name+city+cost)", removed)
    return work.reset_index(drop=True), removed
