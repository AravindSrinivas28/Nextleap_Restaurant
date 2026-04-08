# Optional evaluation checklist (Phase 6)

Lightweight human review per [`ARCHITECTURE.md`](ARCHITECTURE.md) §6.6.

## Relevance spot-check (10 queries)

For each row, run **`POST /api/v1/recommend`** with a distinct preference profile, then score **1–5** (5 = clearly on-brief).

| # | Location / budget / cuisines / notes | Score (1–5) | Notes |
|---|--------------------------------------|-------------|-------|
| 1 | | | |
| 2 | | | |
| … | | | |

## Weak automated signal (optional)

After a successful LLM path (`meta.llm_fallback: false`), spot-check that at least one recommendation `explanation` mentions a user **cuisine** or **location** token. This is a coarse sanity check only, not a quality metric.

## Regression

- Empty retrieval → `recommendations: []`, `suggestions` present.
- LLM failure → `llm_fallback: true`, non-empty ranked list when retrieval matched rows.
