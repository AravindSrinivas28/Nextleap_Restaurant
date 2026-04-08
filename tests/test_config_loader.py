from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from zomato_rec.config_loader import load_app_settings, load_raw_config_dict, redacted_settings_dict
from zomato_rec.paths import find_project_root


def test_find_project_root_from_repo() -> None:
    root = find_project_root()
    assert (root / "pyproject.toml").is_file()
    assert (root / "config" / "default.yaml").is_file()


def test_load_app_settings_default_yaml() -> None:
    root = find_project_root()
    s = load_app_settings(root)
    assert s.retrieval.max_shortlist == 40
    assert s.budget_bands.low.max == 500
    assert s.paths.processed_parquet_path.endswith("restaurants.parquet")


def test_redacted_settings_hides_api_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path
    cfg = root / "config"
    cfg.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\nversion='0'\n", encoding="utf-8")
    default = {
        "paths": {"raw_cache_dir": "data/raw", "processed_parquet_path": "data/p/a.parquet"},
        "budget_bands": {
            "low": {"min": 0, "max": 1},
            "medium": {"min": 1, "max": 2},
            "high": {"min": 2, "max": 3},
        },
        "retrieval": {"max_shortlist": 10, "min_results_warn": 0},
        "llm": {
            "model": "m",
            "temperature": 0,
            "max_output_tokens": 128,
            "timeout_sec": 10,
            "max_retries": 0,
            "base_url": None,
        },
        "features": {"keyword_filter_on_notes": False},
    }
    (cfg / "default.yaml").write_text(yaml.safe_dump(default), encoding="utf-8")

    monkeypatch.setenv("GROQ_API_KEY", "secret-key")
    s = load_app_settings(root)
    assert s.llm.api_key == "secret-key"
    assert s.llm.base_url == "https://api.groq.com/openai/v1"
    d = redacted_settings_dict(s)
    assert d["llm"]["api_key"] == "***set***"
    out = json.dumps(d)
    assert "secret-key" not in out


def test_invalid_yaml_schema_raises(tmp_path: Path) -> None:
    root = tmp_path
    cfg = root / "config"
    cfg.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\nversion='0'\n", encoding="utf-8")
    bad = {"paths": {"raw_cache_dir": "x", "processed_parquet_path": "y"}, "budget_bands": "nope"}
    (cfg / "default.yaml").write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_app_settings(root)


def test_data_path_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path
    cfg = root / "config"
    cfg.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\nversion='0'\n", encoding="utf-8")
    default = {
        "paths": {"raw_cache_dir": "data/raw", "processed_parquet_path": "data/processed/old.parquet"},
        "budget_bands": {
            "low": {"min": 0, "max": 1},
            "medium": {"min": 1, "max": 2},
            "high": {"min": 2, "max": 3},
        },
        "retrieval": {"max_shortlist": 10, "min_results_warn": 0},
        "llm": {
            "model": "m",
            "temperature": 0,
            "max_output_tokens": 128,
            "timeout_sec": 10,
            "max_retries": 0,
            "base_url": None,
        },
        "features": {"keyword_filter_on_notes": False},
    }
    (cfg / "default.yaml").write_text(yaml.safe_dump(default), encoding="utf-8")
    monkeypatch.setenv("DATA_PATH", "/custom/path.parquet")
    merged = load_raw_config_dict(root)
    assert merged["paths"]["processed_parquet_path"] == "/custom/path.parquet"
