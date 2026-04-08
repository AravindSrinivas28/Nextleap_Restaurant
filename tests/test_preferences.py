from __future__ import annotations

import pytest
from pydantic import ValidationError

from zomato_rec.config_loader import load_app_settings
from zomato_rec.norm_config import load_city_aliases, load_cuisine_synonyms
from zomato_rec.paths import find_project_root
from zomato_rec.preferences import UserPreferences, normalize_preferences
from zomato_rec.settings_models import AppSettings


@pytest.fixture
def app_settings() -> AppSettings:
    return load_app_settings(find_project_root())


def test_user_preferences_min_rating_bounds() -> None:
    with pytest.raises(ValidationError):
        UserPreferences(location="Delhi", budget="medium", min_rating=5.1)


def test_user_preferences_empty_location() -> None:
    with pytest.raises(ValidationError):
        UserPreferences(location="   ", budget="low")


def test_normalize_delhi_medium_golden(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="delhi", budget="medium", cuisines=[], min_rating=4.0)
    r = normalize_preferences(
        prefs,
        app_settings,
        city_aliases={},
        cuisine_synonyms={},
    )
    assert r.filter_spec.model_dump() == {
        "city": "Delhi",
        "area_substring": None,
        "cost_min": 500.0,
        "cost_max": 1500.0,
        "cuisine_tokens": [],
        "min_rating": 4.0,
        "exclude_null_rating_if_min_set": True,
    }
    assert r.retrieval_context.notes is None
    assert r.warnings == []


def test_normalize_bengaluru_alias(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="bengaluru", budget="low")
    r = normalize_preferences(
        prefs,
        app_settings,
        city_aliases={"bengaluru": "Bangalore"},
        cuisine_synonyms={},
    )
    assert r.filter_spec.city == "Bangalore"
    assert r.filter_spec.cost_max == 500.0


def test_normalize_pipe_area(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Bangalore | Koramangala", budget="high")
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms={})
    assert r.filter_spec.city == "Bangalore"
    assert r.filter_spec.area_substring == "Koramangala"


def test_normalize_comma_area(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Mumbai, Bandra", budget="high")
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms={})
    assert r.filter_spec.city == "Mumbai"
    assert r.filter_spec.area_substring == "Bandra"


def test_normalize_cuisine_synonym_expansion(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="medium", cuisines=["Chinese"])
    syn = {"chinese": ["indo-chinese", "szechuan"]}
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms=syn)
    assert set(r.filter_spec.cuisine_tokens) == {"chinese", "indo-chinese", "szechuan"}


def test_normalize_cuisine_matches_value_key(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="medium", cuisines=["Indo-Chinese"])
    syn = {"chinese": ["indo-chinese"]}
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms=syn)
    assert set(r.filter_spec.cuisine_tokens) == {"chinese", "indo-chinese"}


def test_normalize_multi_cuisine_or_union(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="medium", cuisines=["Italian", "Mexican"])
    syn = {"italian": ["continental"], "mexican": ["tex-mex"]}
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms=syn)
    assert set(r.filter_spec.cuisine_tokens) >= {"italian", "continental", "mexican", "tex-mex"}


def test_normalize_min_rating_null_policy(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="low", min_rating=None)
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms={})
    assert r.filter_spec.min_rating is None
    assert r.filter_spec.exclude_null_rating_if_min_set is False


def test_metro_umbrella_skips_city_filter_when_not_in_dataset(app_settings: AppSettings) -> None:
    """Bangalore is not a row ``city`` value in the Zomato export; umbrella widens search."""
    prefs = UserPreferences(location="Bangalore", budget="medium", cuisines=[])
    r = normalize_preferences(
        prefs,
        app_settings,
        city_aliases={},
        cuisine_synonyms={},
        known_cities={"btm", "indiranagar", "koramangala 5th block"},
        root=find_project_root(),
    )
    assert r.filter_spec.city is None
    assert any("neighborhood" in w.lower() or "metro" in w.lower() for w in r.warnings)


def test_known_city_warning(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Atlantis", budget="low")
    r = normalize_preferences(
        prefs,
        app_settings,
        city_aliases={},
        cuisine_synonyms={},
        known_cities={"delhi", "bangalore"},
    )
    assert len(r.warnings) == 1
    assert "Atlantis" in r.warnings[0]


def test_high_rating_heuristic_warning(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="low", min_rating=4.9)
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms={})
    assert any("high minimum rating" in w.lower() for w in r.warnings)


def test_retrieval_context_notes(app_settings: AppSettings) -> None:
    prefs = UserPreferences(location="Delhi", budget="low", notes="  family friendly  ")
    r = normalize_preferences(prefs, app_settings, city_aliases={}, cuisine_synonyms={})
    assert r.retrieval_context.notes == "family friendly"


def test_golden_json_stable_shape(app_settings: AppSettings) -> None:
    """Documented golden: prefs JSON -> normalized JSON (stable keys)."""
    raw = {
        "location": "Delhi",
        "budget": "medium",
        "cuisines": ["Italian"],
        "min_rating": 4.0,
        "notes": None,
    }
    prefs = UserPreferences.model_validate(raw)
    r = normalize_preferences(
        prefs,
        app_settings,
        city_aliases={},
        cuisine_synonyms={"italian": ["continental"]},
    )
    out = {
        "filter_spec": r.filter_spec.model_dump(),
        "retrieval_context": r.retrieval_context.model_dump(),
        "warnings": r.warnings,
    }
    expected = {
        "filter_spec": {
            "city": "Delhi",
            "area_substring": None,
            "cost_min": 500.0,
            "cost_max": 1500.0,
            "cuisine_tokens": ["continental", "italian"],
            "min_rating": 4.0,
            "exclude_null_rating_if_min_set": True,
        },
        "retrieval_context": {"notes": None},
        "warnings": [],
    }
    assert out == expected


def test_load_config_files_from_repo() -> None:
    root = find_project_root()
    ca = load_city_aliases(root)
    assert "bengaluru" in ca
    cs = load_cuisine_synonyms(root)
    assert "chinese" in cs
    from zomato_rec.norm_config import load_metro_umbrellas

    assert "bangalore" in load_metro_umbrellas(root)


def test_normalize_uses_repo_config_files(app_settings: AppSettings) -> None:
    root = find_project_root()
    prefs = UserPreferences(location="Bengaluru", budget="medium", cuisines=["Chinese"])
    r = normalize_preferences(prefs, app_settings, root=root)
    assert r.filter_spec.city == "Bangalore"
    assert "indo-chinese" in r.filter_spec.cuisine_tokens
