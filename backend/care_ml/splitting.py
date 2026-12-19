"""Stratified 75:25 train/test split with a fixed seed, saved by patient_id for reproducibility."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from . import config


def stratified_split(patient_ids: pd.Series, y: pd.Series,
                     test_size: float = config.TEST_SIZE,
                     random_state: int = config.RANDOM_SEED) -> pd.DataFrame:
    """Return one row per patient: patient_id, split ('train'/'test'), target."""
    if len(patient_ids) != len(y) or patient_ids.duplicated().any():
        raise ValueError("patient_ids must be unique and aligned with y")
    train_ids, test_ids = train_test_split(
        patient_ids.to_numpy(), test_size=test_size, stratify=y.to_numpy(), random_state=random_state
    )
    split = pd.Series("train", index=patient_ids.to_numpy(), name="split")
    split.loc[test_ids] = "test"
    out = pd.DataFrame({config.ID_COLUMN: patient_ids.to_numpy(),
                        "split": split.loc[patient_ids.to_numpy()].to_numpy(),
                        config.TARGET_NAME: y.to_numpy()})
    return out


def save_split(assignments: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    assignments.to_csv(path, index=False)


def load_split(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={config.ID_COLUMN: str})
