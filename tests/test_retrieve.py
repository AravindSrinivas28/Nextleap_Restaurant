from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from zomato_rec.config_loader import load_app_settings
from zomato_rec.paths import find_project_root
from zomato_rec.preferences import FilterSpec
from zomato_rec.retrieve import (
    apply_filters,
    build_llm_payloads,
    distinct_city_labels,
    retrieve,
    retrieve_from_dataframe,
    retrieve_with_llm_payloads,
    sort_pre_llm,
)


def _fixture_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": ["a1", "a2", "a3", "b1", "b2"],
            "name": ["Zebra", "Alpha", "Mango", "Beta", "Gamma"],
            "city": ["Delhi", "Delhi", "Delhi", "Mumbai", "Delhi"],
            "area": ["CP", "CP", "GK", None, "CP"],
            "raw_cuisines": ["", "", "", "", ""],
            "cuisines": [
                ["italian", "continental"],
                ["chinese"],
                ["north indian"],
                ["chinese"],
                ["italian"],
            ],
            "cost_for_two": [800.0, 600.0, None, 400.0, 1200.0],
            "rating": [4.5, 4.5, 4.0, 3.0, None],
            "review_count": [10, 50, 100, 20, 5],
        }
    )


@pytest.fixture
def app_settings() -> object:
    return load_app_settings(find_project_root())


def test_distinct_city_labels_sorted_unique(app_settings: object, tmp_path: Path) -> None:
    _fixture_df().to_parquet(tmp_path / "r.parquet", index=False)
    labels = distinct_city_labels(app_settings, parquet_path=tmp_path / "r.parquet", root=tmp_path)
    assert labels == ["Delhi", "Mumbai"]


def test_apply_filters_no_city_skips_city_predicate() -> None:
    df = _fixture_df()
    spec = FilterSpec(
        city=None,
        cost_min=100.0,
        cost_max=2000.0,
        cuisine_tokens=["italian"],
        min_rating=4.0,
        exclude_null_rating_if_min_set=True,
    )
    out = apply_filters(df, spec)
    assert set(out["id"].tolist()) == {"a1"}


def test_apply_filters_city_cost_cuisine() -> None:
    df = _fixture_df()
    spec = FilterSpec(
        city="Delhi",
        cost_min=500.0,
        cost_max=1500.0,
        cuisine_tokens=["italian", "continental"],
        min_rating=4.0,
        exclude_null_rating_if_min_set=True,
    )
    out = apply_filters(df, spec)
    # a1 italian, cost 800, rating 4.5; a2 chinese only - drop; a3 north indian - drop; b2 italian but null rating excluded
    assert set(out["id"].tolist()) == {"a1"}


def test_apply_filters_area_substring() -> None:
    df = _fixture_df()
    spec = FilterSpec(
        city="Delhi",
        area_substring="CP",
        cost_min=0.0,
        cost_max=100000.0,
    )
    out = apply_filters(df, spec)
    assert set(out["id"]) >= {"a1", "a2", "b2"}
    assert "a3" not in set(out["id"])


def test_sort_pre_llm_stable_tiebreak() -> None:
    df = pd.DataFrame(
        {
            "id": ["x", "y"],
            "name": ["B", "A"],
            "city": ["D", "D"],
            "area": [None, None],
            "cuisines": [[], []],
            "cost_for_two": [100.0, 100.0],
            "rating": [4.0, 4.0],
            "review_count": [10, 10],
        }
    )
    out = sort_pre_llm(df)
    assert out["name"].tolist() == ["A", "B"]


def test_retrieve_from_dataframe_cap_and_truncated() -> None:
    settings = load_app_settings(find_project_root())
    df = _fixture_df()
    spec = FilterSpec(city="Delhi", cost_min=0.0, cost_max=100000.0)
    res = retrieve_from_dataframe(df, spec, settings, max_shortlist=2)
    assert res.total_matched >= 3
    assert len(res.restaurants) == 2
    assert res.truncated is True
    assert len(res.fallback_order_ids) == 2


def test_retrieve_from_dataframe_empty_suggestions() -> None:
    settings = load_app_settings(find_project_root())
    df = _fixture_df()
    spec = FilterSpec(city="Atlantis", cost_min=0.0, cost_max=100000.0)
    res = retrieve_from_dataframe(df, spec, settings)
    assert res.restaurants == []
    assert res.total_matched == 0
    assert res.truncated is False
    assert any("min_rating" in s or "cuisine" in s for s in res.suggestions)


def test_build_llm_payloads_shape() -> None:
    settings = load_app_settings(find_project_root())
    df = _fixture_df()
    spec = FilterSpec(city="Delhi", cost_min=100.0, cost_max=900.0)
    res = retrieve_from_dataframe(df, spec, settings)
    payloads = build_llm_payloads(res.restaurants)
    assert payloads
    p0 = payloads[0].model_dump()
    assert "raw_cuisines" not in p0
    assert "id" in p0 and "name" in p0


def test_retrieve_with_llm_payloads_from_parquet(tmp_path: Path, app_settings: object) -> None:
    settings = app_settings
    _fixture_df().to_parquet(tmp_path / "restaurants.parquet", index=False)
    spec = FilterSpec(city="Delhi", cost_min=0.0, cost_max=100000.0)
    res, pl = retrieve_with_llm_payloads(
        spec, settings, parquet_path=tmp_path / "restaurants.parquet", root=tmp_path
    )
    assert len(pl) == len(res.restaurants)
    assert {p.id for p in pl} == {r.id for r in res.restaurants}


def test_retrieve_missing_parquet(tmp_path: Path, app_settings: object) -> None:
    settings = app_settings
    spec = FilterSpec(city="X", cost_min=0.0, cost_max=100.0)
    p = tmp_path / "nope.parquet"
    with pytest.raises(FileNotFoundError, match="build_dataset"):
        retrieve(spec, settings, parquet_path=p, root=tmp_path)


def test_golden_fallback_ids_order() -> None:
    settings = load_app_settings(find_project_root())
    df = _fixture_df()
    spec = FilterSpec(city="Delhi", cost_min=0.0, cost_max=100000.0)
    res = retrieve_from_dataframe(df, spec, settings, max_shortlist=10)
    ids = [r.id for r in res.restaurants]
    assert ids == res.fallback_order_ids
    # Sorted: higher rating first; 4.5 rows a1 (rc 10) vs a2 (rc 50) -> a2 first (more reviews)
    assert res.fallback_order_ids[0] == "a2"
