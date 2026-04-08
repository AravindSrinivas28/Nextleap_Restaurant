from __future__ import annotations

import logging
import time
from typing import Any

import pandas as pd
from datasets import Dataset, load_dataset

logger = logging.getLogger(__name__)

DEFAULT_RETRIES = 3
DEFAULT_BACKOFF_SEC = 2.0


def load_hf_table(
    dataset_id: str,
    split: str,
    *,
    retries: int = DEFAULT_RETRIES,
    backoff_sec: float = DEFAULT_BACKOFF_SEC,
) -> pd.DataFrame:
    """
    Download/load the Hugging Face dataset split into a pandas DataFrame.

    Retries with exponential backoff on transient failures.
    """
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            logger.info("Loading dataset %s split=%s (attempt %s/%s)", dataset_id, split, attempt + 1, retries)
            ds = load_dataset(dataset_id, split=split)
            if isinstance(ds, Dataset):
                return ds.to_pandas()
            raise TypeError(f"Expected Dataset for split={split!r}, got {type(ds)}")
        except Exception as e:
            last_exc = e
            logger.warning("HF load failed: %s", e)
            if attempt + 1 >= retries:
                break
            sleep = backoff_sec * (2**attempt)
            logger.info("Retrying in %.1fs", sleep)
            time.sleep(sleep)
    assert last_exc is not None
    raise RuntimeError(f"Failed to load {dataset_id} after {retries} attempts") from last_exc
