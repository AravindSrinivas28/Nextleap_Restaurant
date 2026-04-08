from __future__ import annotations

import pytest

from zomato_rec.__main__ import main
from zomato_rec.config_loader import ensure_llm_configured_for_runtime, load_app_settings


def test_main_default_health() -> None:
    assert main(["health"]) == 0


def test_verify_fails_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("zomato_rec.__main__.load_dotenv", lambda *_a, **_k: None)
    for key in ("GROQ_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    assert main(["verify"]) != 0


def test_verify_ok_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("zomato_rec.__main__.load_dotenv", lambda *_a, **_k: None)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    for key in ("LLM_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    assert main(["verify"]) == 0


def test_ensure_llm_configured_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("GROQ_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    s = load_app_settings()
    assert s.llm.api_key is None
    with pytest.raises(RuntimeError, match="Groq API key"):
        ensure_llm_configured_for_runtime(s)
