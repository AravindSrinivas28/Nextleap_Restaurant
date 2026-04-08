from __future__ import annotations

import math
import re
from typing import Any


def parse_rating(value: Any) -> float | None:
    """
    Parse Zomato-style rating strings (e.g. '4.1/5', '3.8 /5') to float.
    Returns None for NEW, -, empty, or out-of-range values.
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    s = str(value).strip()
    if not s or s in {"-", "NEW", "new", "nan"}:
        return None
    s = re.sub(r"\s+", "", s)
    m = re.match(r"^(\d+(?:\.\d+)?)/5$", s)
    if not m:
        return None
    v = float(m.group(1))
    if 0 <= v <= 5:
        return v
    return None


def parse_cost(value: Any) -> float | None:
    """Parse approx cost for two (numeric string) to float."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    s = str(value).strip()
    if not s or s == "-":
        return None
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def split_cuisines(raw: Any) -> list[str]:
    """Split comma-separated cuisines into normalized lowercase tokens."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return []
    s = str(raw).strip()
    if not s:
        return []
    return [t.strip().lower() for t in s.split(",") if t.strip()]
