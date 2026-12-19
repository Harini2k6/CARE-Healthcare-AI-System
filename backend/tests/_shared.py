"""Shared, cached fixtures: the dataset is parsed once and the pipeline is run once per test session."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

import pandas as pd

from care_ml import config, data, prepare


@lru_cache(maxsize=1)
def _raw() -> pd.DataFrame:
    return data.load_dataset()


def raw_dataset() -> pd.DataFrame:
    """A fresh copy of the loaded dataset (tests may modify their copy)."""
    return _raw().copy()


@lru_cache(maxsize=1)
def pipeline_run() -> tuple[Path, dict, str]:
    """Run the full preprocessing pipeline into a temporary directory. Returns (dir, metadata, sha_before)."""
    sha_before = data.file_sha256(config.DATASET_PATH)
    out = Path(tempfile.mkdtemp(prefix="care_prepare_test_"))
    atexit.register(shutil.rmtree, out, ignore_errors=True)
    metadata = prepare.run(config.DATASET_PATH, out, docs_dir=None)
    return out, metadata, sha_before


def read_output(name: str) -> pd.DataFrame:
    out, _, _ = pipeline_run()
    return pd.read_csv(out / name, dtype={config.ID_COLUMN: str})


@lru_cache(maxsize=1)
def fast_training_run() -> tuple[Path, list[str]]:
    """Train all five models in fast mode (1 grid point, 2-fold CV) into a temp dir, recording every
    CSV file read during training, then evaluate. Returns (dir, paths read during training)."""
    from unittest import mock

    from care_ml import evaluate, model_registry, train

    out = Path(tempfile.mkdtemp(prefix="care_train_test_"))
    atexit.register(shutil.rmtree, out, ignore_errors=True)
    read_paths: list[str] = []
    real_read_csv = pd.read_csv

    def spy(path, *args, **kwargs):
        read_paths.append(str(Path(path).resolve()))
        return real_read_csv(path, *args, **kwargs)

    with mock.patch.object(model_registry.pd, "read_csv", side_effect=spy):
        train.run(fast=True, models_dir=out / "models", results_dir=out / "results", n_jobs=1)
    context = _raw()[[config.ID_COLUMN, "postpartum_hemoglobin", "hemoglobin_third_trimester", "delivery_type"]]
    evaluate.run(out / "models", out / "results", context=context)
    return out, read_paths
