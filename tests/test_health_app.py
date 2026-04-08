from __future__ import annotations

from zomato_rec.app import health


def test_health_handler() -> None:
    body = health()
    assert body["status"] == "ok"
    assert "version" in body
