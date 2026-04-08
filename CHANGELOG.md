# Changelog

All notable changes to this project are documented here. Demo and dataset versions are called out for reproducibility (Phase 6).

## [0.1.0] — 2026-04-08

### Demo stack

| Artifact | Notes |
|----------|--------|
| **App** | `zomato-rec` 0.1.0 (`pyproject.toml`) |
| **Dataset** | `data/processed/restaurants.parquet` from `scripts/build_dataset.py` (HF source per `config/column_map.yaml`) |
| **Test fixture** | `tests/fixtures/restaurants.parquet` (5 rows; offline CI) |
| **LLM** | Groq OpenAI-compatible API; model from `config/default.yaml` → `llm.model` |

### Phase 6

- GitHub Actions CI: `pytest` on push/PR.
- Structured JSON log lines for `retrieval.*`, `llm.*`, and `request_id` (see README).
- `X-Request-ID` middleware on the HTTP app.
