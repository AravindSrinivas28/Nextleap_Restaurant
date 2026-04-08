from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from zomato_rec.config_loader import load_app_settings, resolve_path_under_root
from zomato_rec.ingest.column_map import load_column_map
from zomato_rec.ingest.loader import load_hf_table
from zomato_rec.ingest.profile import build_profile, write_profile
from zomato_rec.ingest.transforms import add_ids, apply_column_rename, clean_frame, dedupe_by_name_city_cost

logger = logging.getLogger(__name__)


class BuildError(Exception):
    """Fatal dataset build failure."""


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _config_file_sha256(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest()


def _read_manifest(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def run_pipeline_on_mapped_frame(mapped: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """
    Run clean → dedupe → add_ids on a frame that already uses internal column names
    (name, city, area, raw_cuisines, approx_cost_raw, rate_raw, review_count).
    """
    row_counts: dict[str, int] = {"after_rename": len(mapped)}
    cleaned, _ = clean_frame(mapped)
    row_counts["after_clean"] = len(cleaned)
    deduped, _ = dedupe_by_name_city_cost(cleaned)
    row_counts["after_dedupe"] = len(deduped)
    final_df = add_ids(deduped)
    column_order = [
        "id",
        "name",
        "city",
        "area",
        "raw_cuisines",
        "cuisines",
        "cost_for_two",
        "rating",
        "review_count",
    ]
    existing = [c for c in column_order if c in final_df.columns]
    rest = [c for c in final_df.columns if c not in existing]
    final_df = final_df[existing + rest]
    return final_df, row_counts


def build_processed_dataset(
    project_root: Path | None = None,
    *,
    force: bool = False,
    skip_if_unchanged: bool = False,
) -> Path:
    """
    Load HF data, transform, write Parquet + manifest + data_profile.json.

    Returns absolute path to the Parquet file.

    Raises:
        BuildError: Empty result or configuration/dataset errors.
        RuntimeError: HF unreachable after retries.
        ValueError: Schema mismatch.
    """
    from zomato_rec.paths import find_project_root

    root = project_root or find_project_root()
    settings = load_app_settings(root)
    parquet_rel = settings.paths.processed_parquet_path
    out_parquet = resolve_path_under_root(parquet_rel, root)
    out_dir = out_parquet.parent
    manifest_path = out_dir / "manifest.json"
    profile_path = out_dir / "data_profile.json"
    column_map_path = root / "config" / "column_map.yaml"
    cmap = load_column_map(column_map_path)
    column_map_hash = _config_file_sha256(column_map_path)

    if skip_if_unchanged and not force:
        man = _read_manifest(manifest_path)
        if man and man.get("column_map_sha256") == column_map_hash and out_parquet.is_file():
            logger.info("Skipping build: manifest matches column_map and Parquet exists")
            return out_parquet

    ds_meta = cmap["dataset"]
    dataset_id = str(ds_meta["id"])
    split = str(ds_meta["split"])
    source_to_target = {str(k): str(v) for k, v in cmap["columns"].items()}

    raw_df = load_hf_table(dataset_id, split)
    row_counts: dict[str, int] = {"loaded": len(raw_df)}

    try:
        mapped = apply_column_rename(raw_df, source_to_target)
    except ValueError as e:
        raise BuildError(str(e)) from e

    final_df, pipe_counts = run_pipeline_on_mapped_frame(mapped)
    row_counts.update(pipe_counts)

    if len(final_df) == 0:
        profile = build_profile(final_df, row_counts)
        write_profile(profile_path, profile)
        raise BuildError(
            "Empty dataset after clean/dedupe; see data_profile.json for row_counts."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    final_df.to_parquet(out_parquet, index=False, engine="pyarrow")

    pq_hash = _file_sha256(out_parquet)
    profile = build_profile(final_df, row_counts)
    write_profile(profile_path, profile)

    try:
        profile_rel = str(profile_path.relative_to(root))
    except ValueError:
        profile_rel = str(profile_path)

    manifest = {
        "dataset_id": dataset_id,
        "split": split,
        "source_rows": row_counts.get("loaded", 0),
        "processed_rows": len(final_df),
        "parquet_path": parquet_rel,
        "parquet_sha256": pq_hash,
        "column_map_sha256": column_map_hash,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "profile_path": profile_rel,
    }
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    logger.info(
        "Wrote %s rows to %s (manifest %s)",
        len(final_df),
        out_parquet,
        manifest_path,
    )
    return out_parquet
