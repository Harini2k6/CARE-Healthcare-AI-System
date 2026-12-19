"""Dataset loading, validation and target construction."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, schema
from .xlsx_reader import read_sheet


class DatasetValidationError(ValueError):
    """Raised when the dataset does not match the approved architecture."""


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _coerce_column(values: pd.Series) -> pd.Series:
    """Numeric if every non-empty value is a number, otherwise text (object dtype, NaN for empty)."""
    non_null = values.dropna()
    if non_null.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
        return pd.to_numeric(values)
    return values.astype(object).where(values.notna(), np.nan)


def load_dataset(path: str | Path = config.DATASET_PATH, sheet: str = config.DATASET_SHEET) -> pd.DataFrame:
    """Load the dataset sheet read-only and return a typed DataFrame (original file untouched)."""
    rows = read_sheet(path, sheet)
    if not rows:
        raise DatasetValidationError(f"Sheet {sheet!r} is empty")
    header = [str(h) if h is not None else "" for h in rows[0]]
    raw = pd.DataFrame(rows[1:], columns=header, dtype=object)
    raw = raw.replace({"": None})
    return pd.DataFrame({c: _coerce_column(raw[c]) for c in raw.columns})


def build_target(df: pd.DataFrame) -> pd.Series:
    """postpartum_anemia_target = 1 if postpartum_hemoglobin < 10.0 g/dL (strict), else 0."""
    hb = pd.to_numeric(df[config.TARGET_SOURCE_COLUMN])
    if hb.isna().any():
        raise DatasetValidationError("postpartum_hemoglobin has missing values; target undefined")
    return (hb < config.HB_THRESHOLD_G_DL).astype(int).rename(config.TARGET_NAME)


@dataclass
class ValidationReport:
    n_rows: int
    n_columns: int
    errors: list[str] = field(default_factory=list)
    checks: dict[str, object] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_dataset(df: pd.DataFrame) -> ValidationReport:
    """Check the raw dataset against the approved architecture. Never mutates df."""
    report = ValidationReport(n_rows=len(df), n_columns=df.shape[1])
    err = report.errors.append

    # Dimensions and column names
    if df.shape != (config.EXPECTED_N_ROWS, config.EXPECTED_N_COLUMNS):
        err(f"shape {df.shape} != ({config.EXPECTED_N_ROWS}, {config.EXPECTED_N_COLUMNS})")
    missing_cols = [c for c in schema.EXPECTED_COLUMNS if c not in df.columns]
    extra_cols = [c for c in df.columns if c not in schema.EXPECTED_COLUMNS]
    if missing_cols:
        err(f"missing columns: {missing_cols}")
    if extra_cols:
        err(f"unexpected columns: {extra_cols}")
    report.checks["column_order_matches"] = list(df.columns) == list(schema.EXPECTED_COLUMNS)
    if missing_cols:
        return report  # later checks need the columns

    # Identifiers
    ids = df[config.ID_COLUMN]
    report.checks["unique_patient_ids"] = int(ids.nunique())
    if ids.isna().any() or ids.duplicated().any():
        err("patient_id has missing or duplicated values")
    report.checks["duplicate_rows"] = int(df.duplicated().sum())
    if report.checks["duplicate_rows"]:
        err("duplicate rows present")

    # Target
    target = build_target(df)
    reference = pd.to_numeric(df[config.TARGET_REFERENCE_COLUMN])
    disagreements = int((target != reference).sum())
    report.checks["target_positives"] = int(target.sum())
    report.checks["target_negatives"] = int((target == 0).sum())
    report.checks["target_prevalence"] = round(float(target.mean()), 4)
    report.checks["target_disagreements_with_postpartum_anemia"] = disagreements
    if disagreements:
        err(f"derived target disagrees with postpartum_anemia in {disagreements} rows")
    if (report.checks["target_positives"], report.checks["target_negatives"]) != (
        config.EXPECTED_POSITIVES, config.EXPECTED_NEGATIVES
    ):
        err("class counts differ from the approved dataset (989 / 4011)")

    # Types and values of every required input column
    type_issues = []
    for col in schema.REQUIRED_INPUT_COLUMNS:
        s = df[col]
        kind = schema.FEATURE_SPECS[col].kind if col in schema.FEATURE_SPECS else schema.NUMERIC
        if kind in (schema.NUMERIC, schema.BINARY) and not pd.api.types.is_numeric_dtype(s):
            type_issues.append(f"{col}: expected numeric, got {s.dtype}")
        elif kind == schema.BINARY and not s.dropna().isin([0, 1]).all():
            type_issues.append(f"{col}: binary column has values outside {{0,1}}")
        elif kind == schema.CATEGORICAL:
            bad = set(s.dropna().unique()) - set(schema.CATEGORY_LEVELS[col])
            if bad:
                type_issues.append(f"{col}: unexpected categories {sorted(bad)}")
    for issue in type_issues:
        err(issue)

    # Missing values in required inputs
    missing = {c: int(df[c].isna().sum()) for c in schema.REQUIRED_INPUT_COLUMNS if df[c].isna().any()}
    report.checks["missing_in_required_inputs"] = missing
    if missing != schema.EXPECTED_FEATURE_MISSING:
        err(f"missing values in inputs {missing} differ from expected {schema.EXPECTED_FEATURE_MISSING}")

    # Plausible hemoglobin range (dictionary: 5-18 g/dL)
    for col in ("hemoglobin_first_trimester", "hemoglobin_second_trimester",
                "hemoglobin_third_trimester", "postpartum_hemoglobin"):
        if not df[col].between(5, 18).all():
            err(f"{col} outside the plausible 5-18 g/dL range")

    report.checks["n_missing_cells_total"] = int(df.isna().sum().sum())
    return report
