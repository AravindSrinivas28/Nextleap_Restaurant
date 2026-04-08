from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from zomato_rec.paths import find_project_root


def _load_yaml_mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing config file: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping at root of {path}")
    return data


def load_city_aliases(root: Path | None = None) -> dict[str, str]:
    """
    Lowercase alias -> canonical city string (as used in dataset / UI).
    """
    project_root = root or find_project_root()
    path = project_root / "config" / "city_aliases.yaml"
    raw = _load_yaml_mapping(path)
    out: dict[str, str] = {}
    for k, v in raw.items():
        if k is None or v is None:
            continue
        key = str(k).strip().lower()
        val = str(v).strip()
        if key and val:
            out[key] = val
    return out


def load_cuisine_synonyms(root: Path | None = None) -> dict[str, list[str]]:
    """
    Primary cuisine key (lowercase) -> list of alternate tokens (stored lowercase).
    """
    project_root = root or find_project_root()
    path = project_root / "config" / "cuisine_synonyms.yaml"
    raw = _load_yaml_mapping(path)
    out: dict[str, list[str]] = {}
    for key, vals in raw.items():
        if key is None:
            continue
        k = str(key).strip().lower()
        if not k:
            continue
        tokens: list[str] = []
        if isinstance(vals, list):
            for v in vals:
                if v is None:
                    continue
                t = str(v).strip().lower()
                if t:
                    tokens.append(t)
        out[k] = tokens
    return out


def load_metro_umbrellas(root: Path | None = None) -> set[str]:
    """
    Lowercase user-facing metro names that are not row-level ``listed_in(city)`` values.

    When the dataset uses neighborhood names in ``city`` (common for Zomato exports),
    searching "Bangalore" would otherwise match zero rows. If ``known_cities`` from the
    Parquet does not contain that term, normalization clears the city filter so budget /
    cuisine / rating still apply across the table.
    """
    project_root = root or find_project_root()
    path = project_root / "config" / "metro_umbrellas.yaml"
    if not path.is_file():
        return set()
    raw = _load_yaml_mapping(path)
    terms = raw.get("match_any_listed_city")
    if terms is None:
        return set()
    if not isinstance(terms, list):
        raise ValueError(f"match_any_listed_city in {path} must be a list")
    out: set[str] = set()
    for t in terms:
        if t is None:
            continue
        s = str(t).strip().lower()
        if s:
            out.add(s)
    return out
