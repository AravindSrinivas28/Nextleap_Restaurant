"""Shared test paths (Phase 6 fixture Parquet)."""

from __future__ import annotations

from pathlib import Path

import pytest

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_PARQUET = _FIXTURES / "restaurants.parquet"


@pytest.fixture
def fixture_parquet_path() -> Path:
    assert FIXTURE_PARQUET.is_file(), f"Missing committed fixture: {FIXTURE_PARQUET}"
    return FIXTURE_PARQUET
