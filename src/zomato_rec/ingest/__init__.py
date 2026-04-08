"""Phase 1: load HF dataset, normalize schema, write Parquet + manifest + profile."""

from zomato_rec.ingest.pipeline import BuildError, build_processed_dataset

__all__ = ["BuildError", "build_processed_dataset"]
