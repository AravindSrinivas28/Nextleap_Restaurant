# Phase-Wise Architecture: AI Restaurant Recommendation (Zomato Use Case)

This document breaks implementation into phases that mirror the problem statement workflow: **data → user input → integration → LLM → display**. Each phase includes **internal components**, **data contracts**, **control flow**, **failure handling**, and **deliverables** so implementation can proceed in parallel where safe.

---

## 1. System context and design principles

### 1.1 End-state context (actors and externals)

```mermaid
flowchart TB
  user[End user]
  app[Recommendation app]
  hf[Hugging Face datasets]
  llm[Groq LLM API]

  user -->|preferences and results| app
  app -->|Phase 1 download| hf
  app -->|shortlist plus prefs| llm
```

### 1.2 End-state data flow

```mermaid
flowchart LR
  subgraph inputs [User input]
    UI[Preferences UI / API]
  end

  subgraph data [Data plane]
    HF[Hugging Face dataset]
    Prep[Preprocess and normalize]
    Store[(Local cache / Parquet / DB)]
  end

  subgraph core [Application core]
    Filter[Filter and shortlist]
    Prompt[Prompt builder]
    LLM[Groq client]
    Validate[Output validation]
  end

  subgraph out [Output]
    View[Results UI]
  end

  HF --> Prep --> Store
  UI --> Filter
  Store --> Filter
  Filter --> Prompt --> LLM --> Validate --> View
```

### 1.3 Design principles (non-negotiable)

| Principle | Rationale |
|-----------|-----------|
| **Retrieve then generate** | Hard filters (location, budget, rating, cuisine) run on structured data before any LLM call. |
| **Bounded LLM input** | Only **N** restaurants (e.g. 20–50) enter the prompt; avoids token blow-up and drift. |
| **Grounded output** | Final response must reference only restaurants present in the shortlist; validate and repair. |
| **Deterministic core** | Same preferences + same dataset snapshot → same shortlist (LLM may vary unless temperature = 0). |
| **Fail closed on bad LLM output** | If parsing/validation fails, fall back to pre-LLM ordering with templated explanations. |

### 1.4 LLM provider: Groq

Phase **4** calls **[Groq](https://groq.com/)** for ranking and natural-language explanations. Groq exposes an **OpenAI-compatible** HTTP API (e.g. Chat Completions), so the adapter can use the official OpenAI Python client pointed at Groq’s base URL, or a thin `httpx` wrapper.

| Item | Convention for this project |
|------|-----------------------------|
| **API key** | Set **`GROQ_API_KEY`** in a **project root** `.env` file (same directory as `pyproject.toml`). The app loads `.env` via `python-dotenv` on startup; **never commit** `.env`. |
| **Base URL** | Default `https://api.groq.com/openai/v1` when not set in YAML (override with `GROQ_BASE_URL` or `LLM_BASE_URL`). |
| **Auth header** | `Authorization: Bearer <GROQ_API_KEY>` (same shape as OpenAI). |
| **Model** | Configure a Groq-supported chat model id (e.g. `llama-3.3-70b-versatile`, `mixtral-8x7b-32768`); ids change over time—see Groq documentation. |
| **Compatibility** | Prompt and response handling match other OpenAI-compatible providers; no separate prompt dialect. |

For backwards compatibility, **`LLM_API_KEY`** may be treated as an alias for the same secret as **`GROQ_API_KEY`** so a single `.env` entry suffices.

---

## 2. Cross-phase reference: canonical types

These names are used consistently below; map them to your language’s structs or Pydantic models.

### 2.1 `Restaurant` (post-ingestion, internal)

| Field | Type | Notes |
|-------|------|--------|
| `id` | string | Stable: hash of name+location+cost or dataset key |
| `name` | string | Display name |
| `city` | string | Normalized |
| `area` | string? | Locality if available |
| `cuisines` | string[] | Normalized tokens |
| `cost_for_two` | number? | Numeric; unit documented (e.g. INR) |
| `rating` | number? | Typically 0–5 |
| `review_count` | int? | For tie-break / confidence |
| `raw_cuisines` | string? | Optional audit trail |

### 2.2 `UserPreferences` (API / UI boundary)

| Field | Type | Notes |
|-------|------|--------|
| `location` | string | City or “City, Area” per product rules |
| `budget` | enum | `low` \| `medium` \| `high` |
| `cuisines` | string[] | User-selected; may be empty = “any” |
| `min_rating` | number? | Inclusive; null = no floor |
| `notes` | string? | Free text for LLM context only |

### 2.3 `RecommendationItem` (response)

| Field | Type | Notes |
|-------|------|--------|
| `id`, `name`, `cuisines`, `rating`, `estimated_cost` | as in `Restaurant` | `estimated_cost` mirrors dataset policy |
| `rank` | int | 1-based after LLM (or fallback) |
| `explanation` | string | One short paragraph |

---

## Phase 0 — Project foundation

### 0.1 Goal

Establish a reproducible engineering baseline: directory layout, dependency locking, configuration schema, secret handling, and a minimal runnable entrypoint so later phases plug in without rework.

### 0.2 Scope

**In scope:** Tooling, env conventions, config files, logging baseline, CI skeleton (optional), `.env.example`.

**Out of scope:** Business logic, dataset logic, UI polish.

### 0.3 Recommended repository layout

```
TaskZomato/
  data/                    # Problem statement, optional small fixtures
  docs/
    ARCHITECTURE.md
  src/
    zomato_rec/            # Or flat modules: ingest, prefs, retrieve, llm, api, ui
      __init__.py
      config.py
      ...
  tests/
  scripts/
    build_dataset.py       # Phase 1 entry
  pyproject.toml / requirements.txt
  .env.example
  README.md
```

### 0.4 Configuration architecture

Use a single **layered config** (defaults → file → environment):

| Layer | Example keys | Purpose |
|-------|----------------|--------|
| Defaults | `llm.max_shortlist: 40`, `llm.timeout_sec: 45` | Sane baselines |
| YAML/TOML | `budget_bands`, `city_aliases` | Editable without code change |
| Environment | **`GROQ_API_KEY`** (in project root `.env`), optional `GROQ_BASE_URL` / `LLM_BASE_URL`, optional `LLM_API_KEY` (alias), `DATA_PATH` | Groq secret and deploy overrides |

**Suggested config sections:**

- `paths`: raw cache dir, processed Parquet path
- `budget_bands`: numeric min/max per `low|medium|high`
- `retrieval`: `max_shortlist`, `min_results_warn`
- `llm`: Groq **model id**, temperature, max output tokens, timeout/retry policy, optional explicit `base_url` (else env or Groq default)
- `features`: flag optional keyword filter on `notes`

### 0.5 Secrets and security

| Secret | Storage | Usage |
|--------|---------|--------|
| **Groq API key** | **Project root `.env`** → loaded into the process environment | Phase 4 adapter; never log or commit |
| Dataset tokens (if private) | Env | Rare for public HF dataset |

Never log full prompts containing user `notes` at **info** level in production; use **debug** behind a flag or redact.

### 0.6 Internal components (Phase 0)

```mermaid
flowchart TB
  subgraph phase0 [Phase 0]
    CFG[config loader]
    LOG[logging setup]
    CLI[CLI / app entry]
  end
  CFG --> CLI
  LOG --> CLI
```

| Component | Responsibility |
|-----------|----------------|
| `config loader` | Merge defaults + file + env; validate required keys |
| `logging setup` | Structured logs: level, phase, request_id (later) |
| `app entry` | `python -m zomato_rec` or FastAPI `uvicorn` — proves wiring |

### 0.7 Failure modes

| Failure | Handling |
|---------|----------|
| Missing env var | Fail fast at startup with explicit message |
| Invalid config file | Schema validation error with path to bad key |

### 0.8 Deliverables

- Locked dependencies (`requirements.txt` or `uv.lock` / `poetry.lock`)
- `.env.example` listing required variables (including **`GROQ_API_KEY`** for Phase 4)
- README section: “Prerequisites” and “First run”
- Empty health route or `main` that prints config summary (no secrets)

### 0.9 Exit criteria

- Fresh clone → install → run entrypoint without import errors
- Config loads; missing critical env fails with a clear error
- No secrets in repository history for this phase

---

## Phase 1 — Data ingestion and schema

### 1.1 Goal

Ingest [ManikaSaini/zomato-restaurant-recommendation](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation), map to the canonical **`Restaurant`** model, clean and deduplicate, and persist a **versioned artifact** so Phases 2–3 run offline and reproducibly.

### 1.2 Scope

**In scope:** Download/load, column mapping, typing, null handling, dedupe, Parquet (or CSV) export, data profile report.

**Out of scope:** User preference parsing, LLM, UI.

### 1.3 Pipeline architecture

```mermaid
flowchart LR
  HF[HF datasets API]
  L[Loader]
  M[Mapper]
  C[Cleaner]
  D[Deduplicator]
  P[Profiler]
  W[Writer Parquet]
  HF --> L --> M --> C --> D --> P --> W
```

### 1.4 Subcomponents

#### 1.4.1 Loader

| Aspect | Detail |
|--------|--------|
| Input | Dataset id + revision (pin commit or `datasets` version in lockfile) |
| Output | Raw `Dataset` / DataFrame in memory |
| Idempotency | Cache HF download under `HF_HOME` or project `data/raw/` |

**Implementation options:** `datasets.load_dataset("ManikaSaini/zomato-restaurant-recommendation")`; handle splits (`train` vs `all`) per actual card.

#### 1.4.2 Schema mapper

| Activity | Detail |
|----------|--------|
| Discover columns | Log actual column names on first run; align to canonical |
| Map | e.g. `Restaurant Name` → `name`, `City` → `city`, `Cuisines` → `raw_cuisines` |
| Coerce types | Parse `cost` strings to float; rating to float |

Maintain a **`column_map.yaml`** (optional) so renames do not require code edits when the dataset schema shifts slightly.

#### 1.4.3 Cleaner

| Rule | Example |
|------|---------|
| Trim strings | Strip whitespace on names and city |
| Empty strings | Treat as null |
| Invalid rating | Out of range → null or drop row (document policy) |
| Cost | Non-numeric → null or impute “unknown” bucket later |

#### 1.4.4 Deduplicator

| Strategy | When |
|----------|------|
| Key-based | Same `name` + `city` + `cost_for_two` → keep row with higher `review_count` or rating |
| Fuzzy | Optional second pass if dataset has noisy duplicates (Phase 6) |

#### 1.4.5 Profiler / QA

Emit **`data_profile.json`** (or markdown):

- Row counts before/after clean
- Null rates per column
- Histogram of ratings, cost
- Top cities by count
- Sample rows for human spot-check

#### 1.4.6 Writer

| Artifact | Purpose |
|----------|---------|
| `data/processed/restaurants.parquet` | Primary input for Phase 3 |
| `data/processed/manifest.json` | `sha256` of file, row count, dataset revision, build timestamp |

### 1.5 Data volume and performance

| Concern | Mitigation |
|---------|------------|
| Full table in memory | Use Polars/Pandas chunking if needed; Parquet is columnar for later partial reads |
| Rebuild cost | Skip rebuild if manifest matches config fingerprint |

### 1.6 Failure modes

| Failure | Handling |
|---------|----------|
| HF unreachable | Retry with backoff; document offline mode using cached Parquet |
| Unexpected columns | Fail mapper with “unknown column X”; update `column_map` |
| Empty result after clean | Abort with profile attached |

### 1.7 Deliverables

- `scripts/build_dataset.py` (or Makefile target `make data`)
- Processed Parquet + manifest
- Short **data dictionary** in README or `docs/DATA.md` (column meanings)

### 1.8 Exit criteria

- One command reproduces `restaurants.parquet` from a clean machine (with network once)
- Documented row count and known limitations (missing ratings, city coverage)

---

## Phase 2 — Preference model and normalization rules

### 2.1 Goal

Convert **`UserPreferences`** into a **`FilterSpec`** (and optional **`RetrievalContext`**) that Phase 3 applies **deterministically**: same input → same predicates.

### 2.2 Scope

**In scope:** Normalization of location, budget, cuisines, rating; optional keyword hints from `notes`.

**Out of scope:** LLM ranking, full-text search across reviews (unless dataset provides a field).

### 2.3 Architecture

```mermaid
flowchart LR
  UP[UserPreferences]
  N[Normalization pipeline]
  FS[FilterSpec]
  RC[RetrievalContext for LLM]
  UP --> N --> FS
  N --> RC
```

### 2.4 Subcomponents

#### 2.4.1 Location normalizer

| Step | Detail |
|------|--------|
| Canonicalize case | `delhi` → `Delhi` |
| Aliases | Map `Bengaluru` ↔ `Bangalore` via config table |
| Parse | If UI allows “City | Area”, split and populate `city` + optional `area_substring` filter |

**Output fields in `FilterSpec`:** `city_normalized`, optional `area_contains`.

#### 2.4.2 Budget resolver

| Input | Output |
|-------|--------|
| `budget: medium` | `cost_for_two_min`, `cost_for_two_max` from config |

**Edge cases:**

- `cost_for_two` null on restaurant: **exclude** from budget filter but keep for “any budget” mode, or tag `cost_unknown=true` and include only if user allows — document choice.

#### 2.4.3 Cuisine matcher

| Step | Detail |
|------|--------|
| Normalize user tokens | Lowercase, trim |
| Expand synonyms | Config: `chinese: [chinese, indo-chinese, szechuan]` |
| Match policy | **ANY** user cuisine matches **ANY** restaurant cuisine token (default) |

**Output:** `required_cuisine_tokens: string[]` — empty list means no cuisine filter.

#### 2.4.4 Rating policy

| Rule | Suggestion |
|------|------------|
| `min_rating` set | Keep rows where `rating >= min_rating` |
| `rating` null | Exclude when min_rating is set; else allow |

#### 2.4.5 Notes handler (optional)

| Mode | Behavior |
|------|----------|
| **LLM-only** | Pass `notes` verbatim in Phase 4; no structural filter |
| **Keyword pre-filter** | If dataset has `establishment_type` or description, simple keyword match reduces shortlist |

Default for minimal scope: **LLM-only** to avoid over-filtering.

### 2.5 `FilterSpec` (suggested shape)

```text
FilterSpec:
  city: string
  area_substring: string | null
  cost_min: number | null
  cost_max: number | null
  cuisine_tokens: string[]   # empty = no filter
  min_rating: number | null
  exclude_null_rating_if_min_set: bool
```

### 2.6 Validation and user feedback

| Input issue | Response |
|-------------|----------|
| Unknown city (not in allowlist from data) | Warning: “Limited or no data for X”; still run or block — product choice |
| Empty cuisines | Valid; means any cuisine |
| `min_rating` > 5 | Validation error |

### 2.7 Failure modes

| Failure | Handling |
|---------|----------|
| Config missing budget band | Fail at startup (Phase 0 config validation) |
| Contradictory filters | Return structured `warnings[]` alongside `FilterSpec` |

### 2.8 Deliverables

- Module `normalize.py` / `preferences.py` with pure functions
- Unit tests: table-driven cases for city, budget, cuisine, rating
- Config snippets: `city_aliases.yaml`, `cuisine_synonyms.yaml`

### 2.9 Exit criteria

- Golden tests: given `UserPreferences` JSON → expected `FilterSpec` JSON
- Documented policies for null rating and null cost

---

## Phase 3 — Integration layer (retrieval and shortlist)

### 3.1 Goal

Execute **`FilterSpec`** against the **`Restaurant`** table, produce an ordered **shortlist** of at most **`max_shortlist`**, and serialize a **compact payload** for the LLM and for response enrichment.

### 3.2 Scope

**In scope:** In-memory or Parquet-backed query, sorting, capping, field projection.

**Out of scope:** Calling LLM.

### 3.3 Architecture

```mermaid
flowchart TB
  DF[(DataFrame / table)]
  Q[Query engine]
  S[Sorter]
  Cap[Cap N]
  Ser[Serializer]
  DF --> Q --> S --> Cap --> Ser
```

### 3.4 Subcomponents

#### 3.4.1 Query engine

| Filter | Implementation |
|--------|----------------|
| City | Equality on `city` |
| Area | `area.contains` or case-insensitive substring |
| Cost | Range on `cost_for_two` with null handling per Phase 2 policy |
| Cuisines | Row matches if intersection of tokens non-empty |
| Rating | `>= min_rating` with null policy |

Use vectorized operations (Pandas/Polars) for speed.

#### 3.4.2 Sorter (pre-LLM ranking key)

Suggested **multi-key sort** (stable):

1. `rating` descending (nulls last)
2. `review_count` descending
3. `name` ascending (deterministic tie-break)

This ordering is the **fallback** if LLM output is invalid.

#### 3.4.3 Cap and sampling (optional)

| Situation | Action |
|-----------|--------|
| Matches > N | Take top N after sort |
| Matches < K_min | Return empty + suggestion “relax cuisine or rating” |
| Very large city | Optional **diversity**: max M per cuisine before cap (advanced) |

#### 3.4.4 Serializer for LLM

Reduce tokens:

| Include | Exclude |
|---------|---------|
| `id`, `name`, `city`, `cuisines`, `cost_for_two`, `rating`, `review_count` | Long descriptions if not needed |
| Optional one-line `vibe` if present in data | Internal hashes unless needed for id |

Output shape: **`LLMRestaurantPayload[]`** — JSON array or markdown table (JSON preferred for parsing).

### 3.5 Service interface (internal)

```text
retrieve(filter_spec: FilterSpec) -> RetrievalResult

RetrievalResult:
  restaurants: Restaurant[]      # length <= max_shortlist
  total_matched: int             # before cap
  truncated: bool                # true if total_matched > len(restaurants)
  fallback_order_ids: string[]   # same as restaurants order pre-LLM
```

### 3.6 Failure modes

| Failure | Handling |
|---------|----------|
| Missing Parquet | Clear error “run build_dataset” |
| Zero results | `RetrievalResult` with empty list + machine-readable `suggestions` |

### 3.7 Deliverables

- `retrieve.py` with `retrieve(...)`
- Benchmark note: latency on full table (target e.g. < 200 ms in-memory)
- Integration test: small embedded CSV fixture

### 3.8 Exit criteria

- For fixed `FilterSpec` and fixture data, output list is stable byte-for-byte (ids order)
- `total_matched` and `truncated` correct when cap applied

---

## Phase 4 — Recommendation engine (Groq LLM)

### 4.1 Goal

Given **`UserPreferences`**, **`RetrievalContext`** (notes), and **`LLMRestaurantPayload[]`**, call **Groq** to produce **top K** ranked ids with **explanations** and optional **summary**, then **validate** against the shortlist and **merge** with canonical restaurant fields. Credentials come from **`GROQ_API_KEY`** in the project **`.env`** (see §1.4).

### 4.2 Scope

**In scope:** Prompt design, adapter, parser, validator, fallback merger.

**Out of scope:** Training models; fine-tuning.

### 4.3 Architecture

```mermaid
flowchart LR
  PB[Prompt builder]
  AD[LLM adapter]
  PR[Parser]
  VAL[Validator]
  FB[Fallback merger]
  PB --> AD --> PR --> VAL --> FB
```

### 4.4 Subcomponents

#### 4.4.1 Prompt builder

| Message | Content |
|---------|---------|
| System | Role; **only** use provided list; output **valid JSON** matching schema; no markdown fences if using JSON mode |
| User | Preferences summary; `notes`; compact JSON array of restaurants |

**Schema instruction (example):**

```json
{
  "summary": "string",
  "ranked": [
    { "id": "string", "explanation": "string" }
  ]
}
```

Require **exactly** the ids from input; **K** = min(5, len(input)) or config `top_k`.

#### 4.4.2 LLM adapter (Groq)

| Concern | Detail |
|---------|--------|
| Provider | **Groq** — OpenAI-compatible Chat Completions (`/v1/chat/completions`) at `https://api.groq.com/openai/v1` unless overridden in config or env |
| Credentials | Read **`GROQ_API_KEY`** from the environment (set via **project root `.env`** in development) |
| Client | e.g. OpenAI Python SDK with `base_url` + `api_key`, or direct HTTP with `Authorization: Bearer …` |
| Parameters | `temperature` low (0–0.3) for stable ranking; `max_tokens` within Groq limits |
| Timeouts | Hard timeout; one retry on transient 5xx / rate limits |
| Errors | Map to typed errors: `LLMTimeout`, `LLMRateLimit`, `LLMBadResponse` |

Optional: strict **JSON** in the assistant message; parse and validate before merging.

#### 4.4.3 Parser

| Step | Detail |
|------|--------|
| Extract JSON | Strip fences if model disobeys; use `json_repair` only as last resort |
| Validate | Pydantic model: types, required keys |
| Order | Preserve model order in `ranked` |

#### 4.4.4 Validator

| Check | Action on failure |
|-------|-------------------|
| Each `id` ∈ shortlist | Drop invalid entries |
| Duplicate ids | Deduplicate keep first |
| Too few items | Fill from fallback order |
| Empty after validation | Full fallback: top K from Phase 3 sort |

#### 4.4.5 Fallback merger

Build **`RecommendationItem[]`**:

- Copy `name`, `cuisines`, `rating`, `estimated_cost` from `Restaurant` by `id`
- Attach `explanation`: LLM string or template: “Matches your medium budget and Italian preference; strong rating.”

### 4.5 Control flow (sequence)

```mermaid
sequenceDiagram
  participant R as Retrieval
  participant P as Prompt builder
  participant L as Groq
  participant V as Validator

  R->>P: shortlist + prefs
  P->>L: messages
  L->>V: raw text
  V->>V: parse + validate ids
  alt invalid or empty
    V->>V: use fallback order + template explanations
  end
```

### 4.6 Token and cost controls

| Knob | Purpose |
|------|---------|
| `max_shortlist` | Caps input tokens |
| Truncate `notes` | e.g. max 200 chars |
| Omit optional fields | Drop `review_count` if not needed |

### 4.7 Failure modes

| Failure | Handling |
|---------|----------|
| Timeout / rate limit | Retry once; then fallback + user message “Using default ranking” |
| Invalid JSON | Fallback |
| Model mentions non-existent restaurant | Stripped by validator |

### 4.8 Deliverables

- `llm/prompts.py`, `llm/client.py`, `llm/validate.py`
- Recorded **fixture**: shortlist JSON + expected parsed output (for tests)
- Optional: `make recommend-dry-run` using stubbed LLM

### 4.9 Exit criteria

- With mocked LLM returning valid JSON, end-to-end merge produces correct `RecommendationItem[]`
- With mocked LLM returning garbage, fallback still returns K valid items from shortlist

---

## Phase 5 — Application surface (input + output)

### 5.1 Goal

Expose an **HTTP API** and/or **CLI/Web UI** that collects **`UserPreferences`**, runs Phase 2 → 3 → 4, returns **`RecommendationItem[]`** plus metadata for UX.

### 5.2 Scope

**In scope:** Validation at boundary, orchestration, error mapping to HTTP, minimal responsive UI or API docs.

**Out of scope:** Auth, multi-tenant accounts (unless required later).

### 5.3 Logical architecture

```mermaid
flowchart TB
  subgraph client [Client]
    WEB[Web UI]
    API_CLIENT[API consumer]
  end
  subgraph server [Server]
    GW[HTTP layer]
    ORCH[Orchestrator]
    P2[Phase 2 normalize]
    P3[Phase 3 retrieve]
    P4[Phase 4 LLM]
  end
  WEB --> GW
  API_CLIENT --> GW
  GW --> ORCH --> P2 --> P3 --> P4
```

### 5.4 Orchestrator (single place for workflow)

| Step | Action |
|------|--------|
| 1 | Parse and validate request → `UserPreferences` |
| 2 | `normalize` → `FilterSpec` + warnings |
| 3 | `retrieve` → `RetrievalResult` |
| 4a | If empty → return 200 with `recommendations: []`, `message`, `suggestions` |
| 4b | Else `recommend` → list |
| 5 | Attach `meta`: `total_matched`, `truncated`, `used_fallback` |

### 5.5 HTTP API (detailed)

**`POST /api/v1/recommend`**

Request body:

```json
{
  "location": "Delhi",
  "budget": "medium",
  "cuisines": ["Italian"],
  "min_rating": 4.0,
  "notes": "family-friendly"
}
```

Response **200** (success, possibly empty results):

```json
{
  "recommendations": [
    {
      "id": "r_123",
      "name": "Example Bistro",
      "cuisines": ["Italian", "Continental"],
      "rating": 4.2,
      "estimated_cost": 1200,
      "rank": 1,
      "explanation": "Fits your medium budget and Italian preference; rated 4.2."
    }
  ],
  "summary": "Here are three strong Italian options in Delhi.",
  "meta": {
    "total_matched": 12,
    "truncated": true,
    "llm_fallback": false,
    "warnings": []
  }
}
```

**Error mapping:**

| Condition | HTTP | Body |
|-----------|------|------|
| Invalid JSON / validation | 422 | `detail` per field |
| Dataset file missing | 503 | `code: data_unavailable` |
| LLM hard failure after retry | 200 | `llm_fallback: true` (prefer graceful degradation) |

### 5.6 Web UI (if applicable)

| Screen | Elements |
|--------|----------|
| Form | Location (select or autocomplete from supported cities), budget radios, cuisine multi-select, min rating slider, notes textarea |
| States | Loading spinner, empty state copy, error toast |
| Results | Card list: name, cuisine chips, rating stars, cost, explanation paragraph |

**Accessibility:** Labels on inputs; sufficient contrast; keyboard submit.

### 5.7 Failure modes

| Failure | UX |
|---------|-----|
| Slow LLM | Show loading; consider streaming summary later (Phase 6) |
| Partial LLM | User still sees fallback-ranked results |

### 5.8 Deliverables

- FastAPI/Flask app or equivalent + `Dockerfile` (optional)
- Static UI or server-rendered templates
- OpenAPI schema export if API-first

### 5.9 Exit criteria

- Manual test script: curl or browser flow hits all states (happy, empty, fallback)
- Response matches problem statement fields on each card

---

## Phase 6 — Quality, observability, and hardening

### 6.1 Goal

Make the system **testable in CI**, **observable in demos**, and **safe to change** without silent regressions.

### 6.2 Scope

**In scope:** Automated tests, logging/metrics hooks, README runbook, optional evaluation checklist.

**Out of scope:** Full MLOps pipeline.

### 6.3 Testing architecture

```mermaid
flowchart LR
  UT[Unit tests]
  IT[Integration tests]
  CT[Contract tests]
  UT --> IT --> CT
```

| Layer | Targets |
|-------|---------|
| Unit | Normalization, filter predicates, JSON parser, validator |
| Integration | Retrieve on fixture Parquet; API with mocked LLM |
| Contract | OpenAPI examples match real responses |

**Fixtures:** Tiny `tests/fixtures/restaurants.parquet` (5–20 rows) committed for speed.

### 6.4 Observability

| Signal | Where | Notes |
|--------|-------|--------|
| `retrieval.total_matched`, `retrieval.latency_ms` | Structured log | Per request |
| `llm.latency_ms`, `llm.tokens` | Log or metrics | If API returns usage |
| `llm.fallback` | Log | Count for quality tracking |
| Correlation id | Header `X-Request-ID` | Propagate through logs |

### 6.5 Operational runbook (README)

- How to refresh data and bump manifest
- How to rotate **Groq** API keys (`.env` / deployment secrets)
- Known cities and how to extend `city_aliases`
- Troubleshooting: empty results, LLM errors

### 6.6 Optional evaluation

| Method | Purpose |
|--------|---------|
| Checklist | 10 queries; human scores relevance 1–5 |
| Automated | Explanations contain user cuisine token (weak signal) |

### 6.7 Deliverables

- CI job running tests on push
- Log format example in README
- Changelog or version tag for dataset + model combo used in demo

### 6.8 Exit criteria

- CI green without network (HF/LLM mocked)
- New contributor can run app using README only

---

## Phase dependency graph

```mermaid
flowchart TB
  P0[Phase 0 Foundation]
  P1[Phase 1 Data ingestion]
  P2[Phase 2 Preference rules]
  P3[Phase 3 Integration / shortlist]
  P4[Phase 4 Groq LLM]
  P5[Phase 5 UI / API]
  P6[Phase 6 Hardening]

  P0 --> P1
  P1 --> P2
  P2 --> P3
  P3 --> P4
  P4 --> P5
  P5 --> P6
```

**Parallelism:** After Phase 1, Phase 2 and Phase 3 skeleton can proceed using fixture data. Phase 4 prompt tuning can proceed with a **frozen** `LLMRestaurantPayload` sample from Phase 3. Phase 5 should start only when **`RecommendationItem`** shape is stable.

---

## Summary table

| Phase | Focus | Key artifact |
|-------|--------|----------------|
| 0 | Tooling, config, secrets | Runnable entry, `.env.example` |
| 1 | Dataset → canonical table | `restaurants.parquet` + manifest |
| 2 | Prefs → `FilterSpec` | Normalizers + tests |
| 3 | `FilterSpec` → shortlist | `retrieve()` + serializer |
| 4 | Shortlist → ranked + explanations | **Groq** adapter + validator + fallback |
| 5 | Orchestration + UI/API | `POST /recommend` + cards |
| 6 | Tests, logs, docs | CI + runbook |

This sequencing minimizes rework: prompts stabilize after the **LLM payload** shape is fixed, and the UI stabilizes after the **response contract** is fixed.
