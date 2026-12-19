"""Small, fully synthetic CARE datasets for fast dataset-run tests (no real or baseline patients)."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from app.input_limits import EXAMPLE_PATIENT, NUMERIC_LIMITS, input_kind
from care_ml import config, schema

HB = ("hemoglobin_first_trimester", "hemoglobin_second_trimester", "hemoglobin_third_trimester")


def make_records(n: int = 200, seed: int = 0) -> list[dict]:
    """Records with the 73 inputs, patient_id, postpartum_hemoglobin and postpartum_anemia.
    Postpartum Hb depends on third-trimester Hb, so the models have a real signal to learn."""
    rng = np.random.default_rng(seed)
    records = []
    for i in range(n):
        rec: dict = {config.ID_COLUMN: f"S{i:04d}"}
        for name in schema.REQUIRED_INPUT_COLUMNS:
            kind, base = input_kind(name), EXAMPLE_PATIENT[name]
            if kind == schema.CATEGORICAL:
                rec[name] = str(rng.choice(schema.CATEGORY_LEVELS[name]))
            elif kind == schema.BINARY:
                rec[name] = int(rng.random() < 0.15) if base == 0 else int(rng.random() < 0.85)
            else:
                lo, hi = NUMERIC_LIMITS[name][:2]
                rec[name] = round(float(np.clip(float(base) * rng.uniform(0.85, 1.15), lo, hi)), 2)
        hb3 = float(rng.uniform(8.5, 13.5))
        rec[HB[2]] = round(hb3, 1)
        rec[HB[1]] = round(hb3 + float(rng.normal(0.3, 0.4)), 1)
        rec[HB[0]] = round(hb3 + float(rng.normal(0.7, 0.5)), 1)
        post = round(hb3 - 1.0 + float(rng.normal(0, 0.6)), 1)
        rec[config.TARGET_SOURCE_COLUMN] = post
        rec[config.TARGET_REFERENCE_COLUMN] = int(post < config.HB_THRESHOLD_G_DL)
        records.append(rec)
    return records


def write_csv(records: list[dict], path: Path, columns: list[str] | None = None) -> Path:
    columns = columns or list(dict.fromkeys(k for r in records for k in r))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for r in records:
            writer.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    return path


def make_interaction_records(n: int = 200, seed: int = 2) -> list[dict]:
    """Records whose outcome depends on an interaction (tobacco_use XOR alcohol_use) that a linear model
    cannot represent, so a tree-based model wins the cross-validation ranking."""
    records = make_records(n, seed)
    rng = np.random.default_rng(seed)
    for r in records:
        a, b = int(rng.random() < 0.5), int(rng.random() < 0.5)
        r["tobacco_use"], r["alcohol_use"] = a, b
        post = round(float(rng.normal(9.0 if a ^ b else 11.5, 0.5)), 1)
        r[config.TARGET_SOURCE_COLUMN] = post
        r[config.TARGET_REFERENCE_COLUMN] = int(post < config.HB_THRESHOLD_G_DL)
    return records
