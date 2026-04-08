from __future__ import annotations

import pandas as pd
import pytest

from zomato_rec.ingest.pipeline import BuildError, run_pipeline_on_mapped_frame
from zomato_rec.ingest.transforms import apply_column_rename, stable_restaurant_id


def test_stable_restaurant_id_deterministic() -> None:
    a = stable_restaurant_id("Jalsa", "Banashankari", 800.0, "Area")
    b = stable_restaurant_id("Jalsa", "Banashankari", 800.0, "Area")
    assert a == b
    assert len(a) == 16


def test_apply_column_rename_missing_column_raises() -> None:
    df = pd.DataFrame({"name": ["a"]})
    with pytest.raises(ValueError, match="missing expected columns"):
        apply_column_rename(df, {"name": "name", "listed_in(city)": "city"})


def test_run_pipeline_dedupes_and_parses() -> None:
    mapped = pd.DataFrame(
        {
            "name": ["R1", "R1", "R2"],
            "city": ["C1", "C1", "C1"],
            "area": ["A1", "A1", "A2"],
            "raw_cuisines": ["Italian, Chinese", "Italian, Chinese", "Indian"],
            "approx_cost_raw": ["500", "500", "300"],
            "rate_raw": ["4.0/5", "3.0/5", "NEW"],
            "review_count": [100, 10, 5],
        }
    )
    out, counts = run_pipeline_on_mapped_frame(mapped)
    assert counts["after_rename"] == 3
    assert counts["after_dedupe"] == 2
    assert len(out) == 2
    r1 = out[out["name"] == "R1"].iloc[0]
    assert r1["rating"] == 4.0
    assert r1["review_count"] == 100
    assert r1["cost_for_two"] == 500.0
    assert "italian" in r1["cuisines"]
    r2 = out[out["name"] == "R2"].iloc[0]
    assert pd.isna(r2["rating"])
    assert r2["cost_for_two"] == 300.0


def test_run_pipeline_empty_after_drop() -> None:
    mapped = pd.DataFrame(
        {
            "name": [pd.NA, " "],
            "city": ["C1", pd.NA],
            "area": [pd.NA, pd.NA],
            "raw_cuisines": ["", ""],
            "approx_cost_raw": ["-", "-"],
            "rate_raw": ["-", "-"],
            "review_count": [0, 0],
        }
    )
    out, _ = run_pipeline_on_mapped_frame(mapped)
    assert len(out) == 0


def test_build_error_type() -> None:
    assert issubclass(BuildError, Exception)
