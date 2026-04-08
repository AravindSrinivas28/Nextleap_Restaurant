# TaskZomato / Nextleap Restaurant

AI-powered restaurant recommendation service (Zomato-style), built in phases per [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Repository: [Nextleap_Restaurant](https://github.com/AravindSrinivas28/Nextleap_Restaurant).

## Prerequisites

- Python **3.11+**
- `pip` or another installer

## First run (Phase 0)

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Copy environment template and adjust when you add LLM integration:

```bash
cp .env.example .env
```

### Commands

| Command | Purpose |
|---------|---------|
| `python -m zomato_rec` | Default: load config and print `ok` (health) |
| `python -m zomato_rec health` | Same as default |
| `python -m zomato_rec config` | Print **redacted** JSON settings (no API key) |
| `python -m zomato_rec config --strict` | Like `config`, but **fails** if no `GROQ_API_KEY` (or alias `LLM_API_KEY` / `OPENAI_API_KEY`) |
| `python -m zomato_rec verify` | **Fails fast** if Groq API key is missing |
| `zomato-rec` | Console script equivalent to `python -m zomato_rec` |

### HTTP health (optional)

```bash
uvicorn zomato_rec.app:app --reload --app-dir src
```

Then open `http://127.0.0.1:8000/` for the **Savor Pulse** web UI, or `http://127.0.0.1:8000/health` for JSON health.

## Phase 5 — API + web UI

**Endpoints** (see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) §5.5):

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/` | Static UI (`static/index.html`) |
| `GET` | `/static/*` | CSS/JS assets |
| `GET` | `/api/v1/locations` | Sorted distinct `city` labels from Parquet (UI picklist) |
| `GET` | `/api/v1/budget-bands` | INR min/max per `low` / `medium` / `high` for helper copy |
| `POST` | `/api/v1/recommend` | Body: `location`, `budget`, `cuisines`, optional `min_rating`, `notes` → recommendations + `meta` |

**Prerequisites:** built Parquet (Phase 1) and `DATA_PATH` or default `config/default.yaml` path; for live LLM ranking, set `GROQ_API_KEY` in `.env`. Missing dataset → **503** with `detail.code: data_unavailable`. No matches → **200** with empty `recommendations`, `message`, and `suggestions` codes.

Run API tests: `pytest tests/test_api_phase5.py -q`.

## Phase 6 — Quality, CI, observability

Implements [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) §6: tests without network, structured logs, runbook, optional evaluation checklist.

### CI

- **GitHub Actions:** `.github/workflows/ci.yml` runs `pytest -q` on push/PR to `main`/`master` (no Hugging Face or live LLM required).
- **Offline fixture:** `tests/fixtures/restaurants.parquet` (5 rows). Regenerate with `python scripts/build_test_fixtures.py`.

### Correlation and metrics

- Every HTTP response includes **`X-Request-ID`** (client may send `X-Request-ID` to correlate with logs).
- The app logs **JSON lines** (one object per `INFO` from orchestrator / recommend), for example:

```text
{"request_id": "b2c4e8f0-...", "retrieval.latency_ms": 42.5, "retrieval.total_matched": 15}
{"llm.completion_tokens": 312, "llm.fallback": false, "llm.latency_ms": 890.2, "llm.prompt_tokens": 1204, "request_id": "b2c4e8f0-..."}
```

Keys match the observability table in the architecture doc (`retrieval.*`, `llm.*`). Token fields appear only when the provider returns usage. Set `LOG_LEVEL=INFO` (or `DEBUG`) when running `uvicorn` to see them.

### Operational runbook

| Task | What to do |
|------|------------|
| **Refresh processed data** | Run `python scripts/build_dataset.py` (see Phase 1). Commit or deploy updated `data/processed/restaurants.parquet` and note the change in [`CHANGELOG.md`](CHANGELOG.md). |
| **Bump manifest / profile** | The build script writes `manifest.json` and `data_profile.json` next to the Parquet; keep them in sync with the file you ship. |
| **Rotate Groq API key** | Update `GROQ_API_KEY` in `.env` or your host’s secret store; restart the API process. No code change. |
| **Extend known cities** | Edit `config/city_aliases.yaml` (and optionally `config/cuisine_synonyms.yaml`), then redeploy. |
| **Empty results** | UI shows suggestions; relax rating, cuisines, or verify city spelling. Check logs for `retrieval.total_matched: 0`. |
| **LLM errors** | Responses still return **200** with `meta.llm_fallback: true` when the model fails; check logs for `llm.fallback` and warnings. |

### Contract and integration tests

- `tests/test_openapi_contract.py` — OpenAPI surface + Pydantic alignment with §5.5.
- `tests/test_phase6_observability.py` — `X-Request-ID`, committed fixture Parquet + API path.

### Optional evaluation

Human checklist and weak automated hints: [`docs/EVALUATION_CHECKLIST.md`](docs/EVALUATION_CHECKLIST.md).

### Versioning

Demo dataset + model combo: see [`CHANGELOG.md`](CHANGELOG.md).

## Phase 1 — Processed dataset

After install, build **`data/processed/restaurants.parquet`** plus **`manifest.json`** and **`data_profile.json`**:

```bash
python scripts/build_dataset.py
```

Use `python scripts/build_dataset.py --help` for `--force` and `--skip-if-unchanged`. Column mapping is in **`config/column_map.yaml`**. Data dictionary: [`docs/DATA.md`](docs/DATA.md).

## Phase 2 — Preferences → `FilterSpec`

Normalize user input deterministically (used by Phase 3 retrieval):

- **`UserPreferences`** → **`FilterSpec`** + **`RetrievalContext`** (notes for the LLM) + **`warnings[]`**
- Config: **`config/city_aliases.yaml`**, **`config/cuisine_synonyms.yaml`**, plus **`budget_bands`** in `config/default.yaml`
- API: `from zomato_rec.preferences import UserPreferences, normalize_preferences` (see tests in `tests/test_preferences.py`)

Filter semantics (null **cost** / **rating**): [`docs/DATA.md`](docs/DATA.md) (Phase 2 section).

## Phase 3 — Retrieval and shortlist

Apply a **`FilterSpec`** to **`data/processed/restaurants.parquet`** (vectorized pandas), sort, cap to **`retrieval.max_shortlist`**, and build **`LLMRestaurantPayload`** lists for Phase 4.

```python
from zomato_rec.config_loader import load_app_settings
from zomato_rec.preferences import UserPreferences, normalize_preferences
from zomato_rec.retrieve import known_cities_lower, retrieve, build_llm_payloads

settings = load_app_settings()
known = known_cities_lower(settings)
nr = normalize_preferences(UserPreferences(location="Delhi", budget="medium"), settings, known_cities=known)
res = retrieve(nr.filter_spec, settings)
payloads = build_llm_payloads(res.restaurants)  # Phase 4 input
# res.total_matched, res.truncated, res.fallback_order_ids, res.suggestions
```

- Missing Parquet → **`FileNotFoundError`** with a pointer to `scripts/build_dataset.py`.
- No matches → empty `restaurants`, **`suggestions`** codes (e.g. `lower_min_rating`).
- In-memory tests / benchmarks: **`retrieve_from_dataframe(...)`**.
- Typical in-memory latency on the full processed file is **well under 200 ms** on a laptop after the DataFrame is loaded (I/O dominates first read).

## Phase 4 — Groq LLM ranking

**`recommend(...)`** builds chat messages, calls **Groq** (OpenAI-compatible API via `openai` SDK), parses JSON `{ "summary", "ranked": [{ "id", "explanation" }] }`, **drops unknown ids**, fills to **`llm.top_k`** from **`fallback_order_ids`**, and returns **`RecommendationItem`** rows.

End-to-end example:

```python
from zomato_rec.config_loader import load_app_settings
from zomato_rec.preferences import UserPreferences, normalize_preferences, RetrievalContext
from zomato_rec.retrieve import known_cities_lower, retrieve
from zomato_rec.recommend import recommend

settings = load_app_settings()
prefs = UserPreferences(location="Bangalore", budget="medium", cuisines=["Chinese"], min_rating=4.0, notes="family friendly")
nr = normalize_preferences(prefs, settings, known_cities=known_cities_lower(settings))
res = retrieve(nr.filter_spec, settings)
rec = recommend(prefs, nr.retrieval_context, res, settings)
# rec.recommendations, rec.summary, rec.llm_fallback
```

- Set **`GROQ_API_KEY`** in project root **`.env`**. Config: **`llm.model`**, **`llm.top_k`**, **`llm.notes_max_chars`**, timeouts/retries in **`config/default.yaml`**.
- **`chat_fn=`** optional for tests (bypasses live API and key check).
- Timeout / rate limit / bad JSON → **`llm_fallback=True`** and template explanations from retrieval order.

Modules: **`zomato_rec/llm/`** (`prompts`, `client`, `parse`, `merge`, `schema`), **`zomato_rec/recommend.py`**.

## Configuration

Layers (later overrides earlier):

1. **`config/default.yaml`** — defaults (paths, budget bands, retrieval, LLM metadata, feature flags).
2. **`config/local.yaml`** — optional, gitignored if you add it for machine-specific overrides (create manually).
3. **Environment variables** — `DATA_PATH`, **`GROQ_API_KEY`** (primary), optional `LLM_API_KEY` / `OPENAI_API_KEY` (aliases), `GROQ_BASE_URL` / `LLM_BASE_URL`, `LOG_LEVEL`.
4. **`.env`** in the **project root** — loaded automatically for local development (`python-dotenv`).

Invalid YAML or schema mismatch causes startup to **fail** with a Pydantic validation error pointing at the bad field.

## Layout

```
config/default.yaml       # App defaults
config/column_map.yaml    # HF column → internal schema (Phase 1)
config/city_aliases.yaml  # Phase 2 city aliases
config/cuisine_synonyms.yaml  # Phase 2 cuisine expansion
src/zomato_rec/           # `ingest/`, `llm/`, `preferences.py`, `retrieve.py`, `recommend.py`
scripts/build_dataset.py  # Phase 1 dataset build
scripts/build_test_fixtures.py  # Regenerate tests/fixtures/restaurants.parquet
tests/
tests/fixtures/           # Phase 6 committed Parquet for fast CI
```

## Phase status

- **Phase 0**: Done — config, logging, CLI health, `/health`, `.env.example`, tests.
- **Phase 1**: Done — HF ingest, clean/dedupe, Parquet + manifest + `data_profile.json`; see `docs/DATA.md`.
- **Phase 2**: Done — `UserPreferences` → `FilterSpec` + `RetrievalContext`; YAML aliases/synonyms; see `docs/DATA.md` (Phase 2).
- **Phase 3**: Done — `retrieve`, `RetrievalResult`, `LLMRestaurantPayload`, `known_cities_lower`; see README above.
- **Phase 4**: Done — Groq chat, JSON parse/validate, merge + fallback; `recommend`, `RecommendResult`, `RecommendationItem`.
- **Phase 5**: Done — FastAPI **Savor Pulse** app: `POST /api/v1/recommend`, `GET /api/v1/locations`, `GET /api/v1/budget-bands`, static UI under `static/`; see § Phase 5 above.
- **Phase 6**: Done — CI workflow, `tests/fixtures` Parquet, `X-Request-ID`, structured JSON metrics (`zomato_rec/observability.py`), OpenAPI contract tests, runbook + changelog above.
