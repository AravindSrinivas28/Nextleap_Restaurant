# Data dictionary (Phase 1)

Processed artifact: **`data/processed/restaurants.parquet`** (path configurable via `config/default.yaml` or `DATA_PATH`).

Source: Hugging Face [`ManikaSaini/zomato-restaurant-recommendation`](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation), `train` split (~51k rows before deduplication).

## Build

```bash
source .venv/bin/activate
pip install -e ".[dev]"
python scripts/build_dataset.py
```

Options:

- `--force` — rebuild even if a matching manifest exists.
- `--skip-if-unchanged` — skip work when `config/column_map.yaml` hash matches `manifest.json` and the Parquet file exists.

Artifacts next to the Parquet file:

- **`manifest.json`** — row counts, SHA-256 of Parquet, dataset id, build timestamp, `column_map` hash.
- **`data_profile.json`** — null rates, histograms, top cities, sample rows (QA).

Hub column mapping lives in **`config/column_map.yaml`** so renames stay out of code.

## Columns (processed)

| Column | Type | Description |
|--------|------|-------------|
| `id` | string | Stable 16-char hex from `sha256(name|city|cost|area)` |
| `name` | string | Restaurant name (trimmed) |
| `city` | string | Listing city from `listed_in(city)` (e.g. area buckets on Zomato) |
| `area` | string | Locality from `location` |
| `raw_cuisines` | string | Original comma-separated cuisines |
| `cuisines` | list[string] | Lowercased tokens split from `raw_cuisines` |
| `cost_for_two` | float | Parsed from `approx_cost(for two people)`; missing/invalid → null |
| `rating` | float | Parsed from `rate` (e.g. `4.1/5`); `NEW`, `-`, invalid → null |
| `review_count` | int | From `votes` |

## Cleaning rules

- Rows without **name** or **city** (after trim) are dropped.
- **Rating** must match `X/5` with X in [0, 5]; spaces allowed around `/`.
- **Cost** must parse as a number (commas stripped).
- **Dedup**: same `name` + `city` + `cost_for_two` → keep row with highest `review_count`, then higher `rating`.

## Known limitations

- **`listed_in(city)`** is a Zomato listing bucket, not always identical to a political city name; use `city` + `area` for UX copy.
- Many rows have **no rating** (`NEW` or unparsed).
- **Offline use**: after one successful build, Parquet + manifest are enough; re-run needs network unless HF cache is warm (`HF_HOME`).

## Phase 2 — How filters use this data

Implemented in `zomato_rec.preferences` → **`FilterSpec`** for Phase 3.

| Policy | Behavior |
|--------|-----------|
| **City / area** | `FilterSpec.city` matches column **`city`** (exact, case-insensitive). If **`city` is null**, no city column filter is applied (used when the user types a **metro umbrella** like “Bangalore” that does not appear in `listed_in(city)` — see **`config/metro_umbrellas.yaml`**). Optional **`area_substring`** matches **`area`** (case-insensitive substring). |
| **Budget** | `cost_min` / `cost_max` from `config/default.yaml` **`budget_bands`**. Rows with **null `cost_for_two`** are **excluded** when a budget band applies (no “unknown cost” bucket in the default path). |
| **Cuisines** | User picks are expanded via **`config/cuisine_synonyms.yaml`**. A row matches if **any** restaurant `cuisines` token intersects the expanded token set (OR across user picks). |
| **Minimum rating** | If `min_rating` is set, rows with **null `rating`** are **excluded** (`exclude_null_rating_if_min_set`). |
| **Notes** | Free text is **not** used for structured filtering (LLM-only in Phase 4 via **`RetrievalContext.notes`**). |

Aliases: **`config/city_aliases.yaml`** (e.g. Bengaluru → Bangalore). Unknown cities vs. the dataset can trigger a **warning** when Phase 2 receives **`known_cities`** from **`zomato_rec.retrieve.known_cities_lower()`** (reads Parquet once).

Phase **3** implementation: **`zomato_rec.retrieve`** — `retrieve(filter_spec, settings)`, `build_llm_payloads`, `retrieve_from_dataframe` for tests.

Phase **4** implementation: **`zomato_rec.recommend.recommend`** and **`zomato_rec.llm/`** (Groq via OpenAI-compatible client).
