#!/usr/bin/env python3
"""Phase 1: download HF Zomato dataset, clean, dedupe, write Parquet + manifest + profile."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from zomato_rec.ingest.pipeline import BuildError, build_processed_dataset
from zomato_rec.logging_config import setup_logging
from zomato_rec.paths import find_project_root


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    root = find_project_root()
    load_dotenv(root / ".env")

    parser = argparse.ArgumentParser(description="Build processed restaurants.parquet from Hugging Face")
    parser.add_argument(
        "--project-root",
        type=Path,
        default=None,
        help="Repository root (default: auto-detect)",
    )
    parser.add_argument("--force", action="store_true", help="Always rebuild even if cache manifest matches")
    parser.add_argument(
        "--skip-if-unchanged",
        action="store_true",
        help="Skip download/transform if manifest matches config/column_map.yaml and Parquet exists",
    )
    args = parser.parse_args(argv)

    try:
        path = build_processed_dataset(
            args.project_root,
            force=args.force,
            skip_if_unchanged=args.skip_if_unchanged,
        )
    except BuildError as e:
        logging.getLogger(__name__).error("%s", e)
        print(e, file=sys.stderr)
        return 1
    except (RuntimeError, ValueError, FileNotFoundError) as e:
        logging.getLogger(__name__).error("%s", e)
        print(e, file=sys.stderr)
        return 1

    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
