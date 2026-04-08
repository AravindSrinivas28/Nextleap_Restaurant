from __future__ import annotations

from pathlib import Path


def find_project_root(start: Path | None = None) -> Path:
    """Locate repo root (directory containing pyproject.toml or config/default.yaml)."""
    current = (start or Path.cwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / "pyproject.toml").is_file():
            return parent
        if (parent / "config" / "default.yaml").is_file():
            return parent
    raise FileNotFoundError(
        "Could not find project root (no pyproject.toml or config/default.yaml in parents of "
        f"{current})"
    )
