from __future__ import annotations

from zomato_rec.llm.parse import extract_json_object, parse_llm_response


def test_extract_json_plain() -> None:
    d = extract_json_object('{"summary": "x", "ranked": []}')
    assert d == {"summary": "x", "ranked": []}


def test_extract_json_fenced() -> None:
    raw = """```json
{"summary": "hi", "ranked": [{"id": "1", "explanation": "a"}]}
```"""
    d = extract_json_object(raw)
    assert d is not None
    assert d["summary"] == "hi"


def test_extract_json_embedded() -> None:
    raw = 'Here you go:\n{"ranked": [], "summary": null}\nThanks.'
    d = extract_json_object(raw)
    assert d == {"ranked": [], "summary": None}


def test_parse_llm_response_valid() -> None:
    p = parse_llm_response({"summary": "s", "ranked": [{"id": "a", "explanation": "e"}]})
    assert p is not None
    assert p.ranked[0].id == "a"


def test_parse_llm_response_invalid() -> None:
    assert parse_llm_response({"ranked": "nope"}) is None
