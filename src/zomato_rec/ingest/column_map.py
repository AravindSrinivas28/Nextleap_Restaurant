from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_column_map(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"column_map root must be a mapping: {path}")
    if "columns" not in data or not isinstance(data["columns"], dict):
        raise ValueError(f"column_map must contain 'columns' mapping: {path}")
    if "dataset" not in data or not isinstance(data["dataset"], dict):
        raise ValueError(f"column_map must contain 'dataset' section: {path}")
    return data
