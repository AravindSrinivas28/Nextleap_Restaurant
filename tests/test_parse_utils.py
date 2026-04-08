from __future__ import annotations

import pytest

from zomato_rec.ingest.parse_utils import parse_cost, parse_rating, split_cuisines


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("4.1/5", 4.1),
        ("3.8 /5", 3.8),
        ("4.9 /5", 4.9),
        ("NEW", None),
        ("-", None),
        ("", None),
        ("nan", None),
    ],
)
def test_parse_rating(raw: str, expected: float | None) -> None:
    assert parse_rating(raw) == expected


def test_parse_rating_none_and_nan() -> None:
    assert parse_rating(None) is None
    assert parse_rating(float("nan")) is None


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("800", 800.0),
        ("1,200", 1200.0),
        ("-", None),
        ("", None),
    ],
)
def test_parse_cost(raw: str, expected: float | None) -> None:
    assert parse_cost(raw) == expected


def test_split_cuisines() -> None:
    assert split_cuisines("North Indian, Chinese") == ["north indian", "chinese"]
    assert split_cuisines("") == []
    assert split_cuisines(None) == []
    assert split_cuisines(float("nan")) == []
