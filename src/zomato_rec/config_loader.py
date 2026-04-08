from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from zomato_rec.paths import find_project_root
from zomato_rec.settings_models import AppSettings


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Root of {path} must be a mapping, got {type(data).__name__}")
    return data


def _local_yaml_path(root: Path) -> Path:
    return root / "config" / "local.yaml"


def load_raw_config_dict(root: Path | None = None) -> dict[str, Any]:
    """Load default.yaml, merge local.yaml if present, apply path env overrides."""
    project_root = root or find_project_root()
    default_path = project_root / "config" / "default.yaml"
    merged = _load_yaml(default_path)
    local_path = _local_yaml_path(project_root)
    if local_path.is_file():
        merged = _deep_merge(merged, _load_yaml(local_path))

    data_path = os.environ.get("DATA_PATH")
    if data_path:
        paths = dict(merged.get("paths") or {})
        paths["processed_parquet_path"] = data_path
        merged["paths"] = paths

    return merged


GROQ_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"


def _resolve_llm_secrets(data: dict[str, Any]) -> dict[str, Any]:
    """Inject Groq/OpenAI-compatible API key and base URL from env into llm section."""
    out = dict(data)
    llm = dict(out.get("llm") or {})
    if not llm.get("api_key"):
        llm["api_key"] = (
            os.environ.get("GROQ_API_KEY")
            or os.environ.get("LLM_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
    if llm.get("base_url") in (None, ""):
        llm["base_url"] = os.environ.get("GROQ_BASE_URL") or os.environ.get("LLM_BASE_URL")
    if llm.get("base_url") in (None, ""):
        llm["base_url"] = GROQ_DEFAULT_BASE_URL
    out["llm"] = llm
    return out


def load_app_settings(root: Path | None = None) -> AppSettings:
    """
    Merge defaults + config/local.yaml + DATA_PATH env + LLM secrets.

    Raises:
        FileNotFoundError: Missing default.yaml or project root.
        pydantic.ValidationError: Invalid schema or inconsistent values.
    """
    merged = _resolve_llm_secrets(load_raw_config_dict(root))
    return AppSettings.model_validate(merged)


def redacted_settings_dict(settings: AppSettings) -> dict[str, Any]:
    """Serialize settings for logging / CLI; never print API keys."""
    data = settings.model_dump(mode="json")
    llm = dict(data.get("llm") or {})
    if llm.get("api_key"):
        llm["api_key"] = "***set***"
    else:
        llm["api_key"] = None
    data["llm"] = llm
    return data


def ensure_llm_configured_for_runtime(settings: AppSettings) -> None:
    """
    Fail fast when LLM credentials are required (e.g. verify / recommend).

    Raises:
        RuntimeError: If no API key is available.
    """
    if not settings.llm.api_key:
        raise RuntimeError(
            "Groq API key is required but missing. Set GROQ_API_KEY in project root .env "
            "(or LLM_API_KEY / OPENAI_API_KEY as aliases). See .env.example."
        )


def resolve_path_under_root(relative: str, root: Path | None = None) -> Path:
    """Resolve a config path relative to project root."""
    project_root = root or find_project_root()
    return (project_root / relative).resolve()
