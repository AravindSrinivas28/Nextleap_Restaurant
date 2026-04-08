#!/usr/bin/env python3
"""Regenerate ``tests/fixtures/restaurants.parquet`` (small offline dataset for CI)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "restaurants.parquet"


def main() -> None:
    df = pd.DataFrame(
        {
            "id": ["f1", "f2", "f3", "f4", "f5"],
            "name": ["Fixture North", "Fixture Chinese", "Fixture Italian", "Fixture Casual", "Fixture Fine"],
            "city": ["Delhi", "Delhi", "Mumbai", "Delhi", "Mumbai"],
            "area": ["CP", "GK", "Bandra", None, "BKC"],
            "raw_cuisines": ["", "", "", "", ""],
            "cuisines": [
                ["north indian", "mughlai"],
                ["chinese"],
                ["italian", "continental"],
                ["cafe", "continental"],
                ["fine dining", "italian"],
            ],
            "cost_for_two": [700.0, 550.0, 1400.0, 400.0, 2500.0],
            "rating": [4.3, 4.1, 4.6, 3.9, 4.8],
            "review_count": [120, 80, 200, 30, 90],
        }
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print("Wrote", OUT, f"({len(df)} rows)")


if __name__ == "__main__":
    main()
