"""Validation, column mapping and missing-data rules for uploaded CARE datasets.

This is the general validator for new datasets. The strict validator for the approved 5,000-row
baseline (care_ml.data.validate_dataset) is unchanged and still used by care_ml.prepare.

Rules (reused from the approved schema and the Phase 5 API input rules, app.input_limits):
* Columns: exact schema names, plus an explicit user-supplied alias map {source name: schema name}.
  No fuzzy matching. Surrounding whitespace in headers is stripped; nothing else is normalised.
* Required columns: the three antenatal hemoglobin inputs (labelled mode also needs
  postpartum_hemoglobin). The other 70 inputs are optional; a missing optional column is added as
  all-null and its values are imputed by the training-fitted pipeline.
* Cells: numeric values must parse as finite numbers inside the API plausibility limits; binary
  values must be 0/1; categories must be one of the fixed schema levels. An invalid cell is reported
  and blocks its row; it is never turned into a missing value.
* Rows: blocked if any antenatal Hb is missing, if any cell is invalid, or if more than
  INSUFFICIENT_INFO_FRACTION of the optional inputs are missing. Warned if more than
  IMPUTATION_WARN_FRACTION are missing.
* Duplicates: exact duplicate records are dropped (first kept); a patient_id that appears with
  different data is a conflict and every row with that id is blocked.
* Target (labelled mode): postpartum_hemoglobin < 10.0 g/dL. A missing or invalid value excludes the
  row; a supplied postpartum_anemia that is invalid or disagrees with the derived target excludes the
  row. The target is never imputed.
* Leakage and other non-input columns are dropped and reported; they never reach the model.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.input_limits import NON_NULLABLE, NUMERIC_LIMITS, input_kind

from . import config, schema
from .xlsx_reader import list_sheets, read_sheet

LABELLED = "labelled"
UNLABELLED = "unlabelled"

ESSENTIAL_INPUTS: tuple[str, ...] = tuple(NON_NULLABLE)
OPTIONAL_INPUTS: tuple[str, ...] = tuple(c for c in schema.REQUIRED_INPUT_COLUMNS if c not in ESSENTIAL_INPUTS)
TARGET_COLUMNS: tuple[str, ...] = (config.TARGET_SOURCE_COLUMN, config.TARGET_REFERENCE_COLUMN)
# Postpartum Hb is checked with the same plausibility limits as the antenatal Hb inputs.
TARGET_HB_LIMITS: tuple[float, float] = NUMERIC_LIMITS["hemoglobin_third_trimester"][:2]
MAPPABLE_COLUMNS: frozenset[str] = frozenset(schema.REQUIRED_INPUT_COLUMNS + (config.ID_COLUMN,) + TARGET_COLUMNS)
GENERATED_ID_PREFIX = "__row_"
MAX_LISTED_CELL_ISSUES = 500

# Row statuses
USABLE = "usable"
BLOCKED = "blocked"
DUPLICATE_DROPPED = "duplicate_dropped"
TARGET_EXCLUDED = "target_excluded"


class DatasetInputError(ValueError):
    """The file itself cannot be read as a table."""


# ------------------------------------------------------------------------------------------------
# Reading
# ------------------------------------------------------------------------------------------------
def read_table(path: str | Path, sheet: str | None = None) -> pd.DataFrame:
    """Read a CSV or XLSX file as raw cells (no type conversion). Duplicate headers are preserved.

    For a workbook without a named sheet, the first sheet whose header row contains at least one CARE
    column name is used (workbooks often start with a README sheet), else the first sheet. The sheet
    used is recorded in `DataFrame.attrs["sheet"]`."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
    elif path.suffix.lower() == ".xlsx":
        sheets = list_sheets(path)
        if not sheets:
            raise DatasetInputError("the workbook has no sheets")
        if sheet is not None and sheet not in sheets:
            raise DatasetInputError(f"sheet {sheet!r} not found; the workbook has {sheets}")
        rows = None
        for name in ([sheet] if sheet else sheets):
            candidate = read_sheet(path, name)
            header = {str(h).strip() for h in (candidate[0] if candidate else []) if h is not None}
            if sheet or header & MAPPABLE_COLUMNS:
                rows, sheet = candidate, name
                break
        if rows is None:
            sheet = sheets[0]
            rows = read_sheet(path, sheet)
    else:
        raise DatasetInputError(f"unsupported file type {path.suffix!r}; use .csv or .xlsx")
    if not rows:
        raise DatasetInputError("the file is empty")
    header = ["" if h is None else str(h) for h in rows[0]]
    body = [list(r) + [None] * (len(header) - len(r)) for r in rows[1:]]
    if any(len(r) > len(header) for r in body):
        raise DatasetInputError("some rows have more cells than the header")
    body = [r for r in body if any(not _is_blank(v) for v in r)]          # skip fully empty lines
    table = pd.DataFrame(body, columns=header, dtype=object)
    table.attrs["sheet"] = sheet
    return table


# ------------------------------------------------------------------------------------------------
# Column mapping
# ------------------------------------------------------------------------------------------------
@dataclass
class ColumnMapping:
    rename: dict[str, str]                   # source header -> schema name, for every used column
    report: dict
    errors: list[str] = field(default_factory=list)


def map_columns(columns, aliases: dict[str, str] | None = None) -> ColumnMapping:
    """Map source headers to schema names: exact matches first, then the explicit alias map."""
    aliases = dict(aliases or {})
    headers = [str(c).strip() for c in columns]
    errors: list[str] = []

    blank = [i + 1 for i, h in enumerate(headers) if not h]
    if blank:
        errors.append(f"blank column header(s) at position(s) {blank}")
    dup_headers = sorted({h for h in headers if h and headers.count(h) > 1})
    if dup_headers:
        errors.append(f"duplicate column headers: {dup_headers}")

    for src, dst in aliases.items():
        if src not in headers:
            errors.append(f"alias source column {src!r} is not in the file")
        if dst not in MAPPABLE_COLUMNS:
            errors.append(f"alias {src!r} -> {dst!r}: {dst!r} is not a CARE input, id or target column")
        if src in MAPPABLE_COLUMNS and src != dst:
            errors.append(f"alias source {src!r} is itself a CARE column name; remove the alias")

    rename: dict[str, str] = {}
    exact, aliased, unexpected, leakage, ignored_known = [], {}, [], [], []
    for h in headers:
        if not h or h in rename:
            continue
        if h in aliases:
            rename[h] = aliases[h]
            aliased[h] = aliases[h]
        elif h in MAPPABLE_COLUMNS:
            rename[h] = h
            exact.append(h)
        elif h in schema.LEAKAGE_COLUMNS:
            leakage.append(h)
        elif h in schema.EXPECTED_COLUMNS:
            ignored_known.append(h)
        else:
            unexpected.append(h)

    targets = list(rename.values())
    conflicts = sorted({t for t in targets if targets.count(t) > 1})
    if conflicts:
        errors.append(f"several source columns map to the same CARE column: {conflicts}")

    mapped = set(targets)
    report = {
        "n_source_columns": len(headers),
        "exact_matches": len(exact),
        "aliased": aliased,
        "missing_essential_columns": [c for c in ESSENTIAL_INPUTS if c not in mapped],
        "missing_optional_columns": [c for c in OPTIONAL_INPUTS if c not in mapped],
        "id_column_present": config.ID_COLUMN in mapped,
        "target_columns_present": [c for c in TARGET_COLUMNS if c in mapped],
        "leakage_columns_dropped": leakage,
        "known_non_input_columns_ignored": ignored_known,
        "unexpected_columns_ignored": unexpected,
    }
    if report["missing_essential_columns"]:
        errors.append(f"required hemoglobin column(s) missing: {report['missing_essential_columns']}")
    return ColumnMapping(rename=rename, report=report, errors=errors)


def detect_mode(columns, aliases: dict[str, str] | None = None) -> str:
    """labelled if postpartum_hemoglobin is present (directly or through an alias), else unlabelled."""
    mapping = map_columns(columns, aliases)
    return LABELLED if config.TARGET_SOURCE_COLUMN in mapping.rename.values() else UNLABELLED


# ------------------------------------------------------------------------------------------------
# Cell parsing (strict: an invalid value is an error, never a missing value)
# ------------------------------------------------------------------------------------------------
def _is_blank(v) -> bool:
    if v is None or v is pd.NA or v is pd.NaT:
        return True
    if isinstance(v, (float, np.floating)) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip() == ""


def _number(v) -> float:
    if isinstance(v, (bool, np.bool_)):
        raise ValueError("boolean where a number is expected")
    if isinstance(v, (int, float, np.integer, np.floating)):
        x = float(v)
    elif isinstance(v, str):
        x = float(v.strip())
    else:
        raise ValueError(f"unsupported value type {type(v).__name__}")
    if not math.isfinite(x):
        raise ValueError("not a finite number")
    return x


def parse_cell(name: str, value) -> tuple[object, str | None]:
    """Return (parsed value or NaN if blank, error code or None) for one input cell."""
    if _is_blank(value):
        return np.nan, None
    kind = input_kind(name)
    if kind == schema.CATEGORICAL:
        if not isinstance(value, str):
            return np.nan, "invalid_type"
        v = value.strip()
        return (v, None) if v in schema.CATEGORY_LEVELS[name] else (np.nan, "unknown_category")
    if kind == schema.BINARY:
        if isinstance(value, (bool, np.bool_)):
            return float(value), None
        try:
            x = _number(value)
        except ValueError:
            return np.nan, "invalid_type"
        return (x, None) if x in (0.0, 1.0) else (np.nan, "invalid_binary")
    try:
        x = _number(value)
    except ValueError:
        return np.nan, "invalid_type"
    lo, hi = NUMERIC_LIMITS[name][:2]
    return (x, None) if lo <= x <= hi else (np.nan, "out_of_range")


def _parse_target(hb_value, ref_value, has_ref: bool) -> tuple[float, str]:
    """(target 0/1 or NaN, status). Status: valid | missing | invalid | invalid_reference | conflict."""
    if _is_blank(hb_value):
        return np.nan, "missing"
    try:
        hb = _number(hb_value)
    except ValueError:
        return np.nan, "invalid"
    if not TARGET_HB_LIMITS[0] <= hb <= TARGET_HB_LIMITS[1]:
        return np.nan, "invalid"
    target = float(hb < config.HB_THRESHOLD_G_DL)
    if has_ref and not _is_blank(ref_value):
        if isinstance(ref_value, (bool, np.bool_)):
            ref = float(ref_value)
        else:
            try:
                ref = _number(ref_value)
            except ValueError:
                return np.nan, "invalid_reference"
        if ref not in (0.0, 1.0):
            return np.nan, "invalid_reference"
        if ref != target:
            return np.nan, "conflict"
    return target, "valid"


# ------------------------------------------------------------------------------------------------
# Whole-dataset validation
# ------------------------------------------------------------------------------------------------
@dataclass
class DatasetValidation:
    mode: str
    inputs: pd.DataFrame            # the 73 typed inputs (NaN = missing), one row per source row
    patient_ids: pd.Series
    target: pd.Series               # 0/1, NaN where unusable (labelled mode); all NaN otherwise
    rows: pd.DataFrame              # per-row status, reasons, warnings and imputed inputs
    report: dict
    errors: list[str]               # dataset-level problems; if any, nothing may be trained or scored

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def usable_mask(self) -> pd.Series:
        return self.rows["status"] == USABLE


def validate_records(raw: pd.DataFrame, aliases: dict[str, str] | None = None,
                     mode: str | None = None) -> DatasetValidation:
    """Validate an uploaded table (raw cells). Never mutates `raw`."""
    mapping = map_columns(raw.columns, aliases)
    mode = mode or (LABELLED if config.TARGET_SOURCE_COLUMN in mapping.rename.values() else UNLABELLED)
    errors = list(mapping.errors)
    if mode == LABELLED and config.TARGET_SOURCE_COLUMN not in mapping.rename.values():
        errors.append(f"labelled training needs a {config.TARGET_SOURCE_COLUMN!r} column; the target is "
                      f"defined as {config.TARGET_SOURCE_COLUMN} < {config.HB_THRESHOLD_G_DL} g/dL and is never imputed")
    n = len(raw)
    if n == 0:
        errors.append("the file has no data rows")

    # Positional access survives duplicate or blank headers (those are reported above as errors).
    headers = [str(c).strip() for c in raw.columns]
    col_of = {dst: headers.index(src) for src, dst in mapping.rename.items()}
    cells = raw.to_numpy(dtype=object)

    def column(name):
        return cells[:, col_of[name]] if name in col_of else np.full(n, None, dtype=object)

    row_numbers = np.arange(1, n + 1)
    # Patient ids
    if config.ID_COLUMN in col_of:
        ids = [None if _is_blank(v) else str(v).strip() for v in column(config.ID_COLUMN)]
    else:
        ids = [None] * n
    generated = [i is None for i in ids]
    ids = [f"{GENERATED_ID_PREFIX}{r}" if i is None else i for i, r in zip(ids, row_numbers)]

    # Inputs
    typed = {}
    issues: list[dict] = []
    row_errors: list[list[str]] = [[] for _ in range(n)]
    for name in schema.REQUIRED_INPUT_COLUMNS:
        values = column(name)
        parsed = np.empty(n, dtype=object)
        for i, v in enumerate(values):
            parsed[i], code = parse_cell(name, v)
            if code:
                issues.append({"row": int(row_numbers[i]), "patient_id": ids[i], "column": name,
                               "value": str(v), "problem": code})
                row_errors[i].append(f"{name}: {code}")
        if input_kind(name) == schema.CATEGORICAL:
            typed[name] = pd.Series(parsed, dtype=object)
        else:
            typed[name] = pd.Series(parsed, dtype=float)
    inputs = pd.DataFrame(typed, columns=list(schema.REQUIRED_INPUT_COLUMNS))
    inputs.index = row_numbers

    # Target
    target = np.full(n, np.nan)
    target_status = np.full(n, "not_applicable", dtype=object)
    if mode == LABELLED and config.TARGET_SOURCE_COLUMN in col_of:
        has_ref = config.TARGET_REFERENCE_COLUMN in col_of
        hb_vals, ref_vals = column(config.TARGET_SOURCE_COLUMN), column(config.TARGET_REFERENCE_COLUMN)
        for i in range(n):
            target[i], target_status[i] = _parse_target(hb_vals[i], ref_vals[i], has_ref)

    # Row-level rules
    status = np.full(n, USABLE, dtype=object)
    reasons: list[list[str]] = [[] for _ in range(n)]
    warns: list[list[str]] = [[] for _ in range(n)]
    imputed_lists: list[list[str]] = []
    missing = inputs.isna().to_numpy()
    invalid_cells = {(d["row"], d["column"]) for d in issues}
    for i in range(n):
        r = int(row_numbers[i])
        imputed = [c for j, c in enumerate(schema.REQUIRED_INPUT_COLUMNS)
                   if missing[i, j] and c in OPTIONAL_INPUTS and (r, c) not in invalid_cells]
        imputed_lists.append(imputed)
        essential_missing = [c for c in ESSENTIAL_INPUTS if pd.isna(inputs.at[r, c]) and (r, c) not in invalid_cells]
        if essential_missing:
            reasons[i].append(f"missing essential hemoglobin: {essential_missing}")
        if row_errors[i]:
            reasons[i].append("invalid value(s): " + "; ".join(row_errors[i]))
        frac = len(imputed) / len(OPTIONAL_INPUTS)
        if frac > config.INSUFFICIENT_INFO_FRACTION:
            reasons[i].append(f"insufficient information: {len(imputed)}/{len(OPTIONAL_INPUTS)} optional inputs "
                              f"missing (limit {config.INSUFFICIENT_INFO_FRACTION:.0%})")
        elif frac > config.IMPUTATION_WARN_FRACTION:
            warns[i].append(f"{len(imputed)}/{len(OPTIONAL_INPUTS)} optional inputs missing and will be imputed "
                            f"(more than {config.IMPUTATION_WARN_FRACTION:.0%})")
        elif imputed:
            warns[i].append(f"{len(imputed)} optional input(s) missing and will be imputed")
        if generated[i]:
            warns[i].append("no patient_id; a row number id was assigned")
        if reasons[i]:
            status[i] = BLOCKED

    # Duplicates: compare every mapped column's raw cell text (id included).
    used_cols = sorted(col_of)
    keys = pd.DataFrame({c: ["" if _is_blank(v) else str(v).strip() for v in column(c)] for c in used_cols})
    exact_dup = keys.duplicated(keep="first").to_numpy() if used_cols else np.zeros(n, bool)
    for i in np.flatnonzero(exact_dup):
        status[i] = DUPLICATE_DROPPED
        reasons[i].append("exact duplicate of an earlier record")
    conflicting_ids: list[str] = []
    real_ids = pd.Series([None if g else x for x, g in zip(ids, generated)])
    kept = ~exact_dup
    kept_ids = real_ids[kept & real_ids.notna().to_numpy()]
    dup_ids = kept_ids[kept_ids.duplicated(keep=False)]
    for pid in sorted(set(dup_ids)):
        # Exact copies were dropped above, so the remaining rows with this id differ in content.
        conflicting_ids.append(pid)
        for i in np.flatnonzero(kept & (real_ids == pid).to_numpy()):
            status[i] = BLOCKED
            reasons[i].append(f"patient_id {pid!r} appears with conflicting data")

    # Target exclusion (labelled mode) only for otherwise usable rows; reasons are kept for all rows.
    if mode == LABELLED:
        for i in range(n):
            if target_status[i] != "valid":
                reasons[i].append(f"target {target_status[i]}")
                if status[i] == USABLE:
                    status[i] = TARGET_EXCLUDED

    rows = pd.DataFrame({
        "row": row_numbers, config.ID_COLUMN: ids, "status": status,
        "reasons": ["; ".join(r) for r in reasons], "warnings": ["; ".join(w) for w in warns],
        "n_imputed": [len(x) for x in imputed_lists], "imputed_inputs": [",".join(x) for x in imputed_lists],
        "target_status": target_status,
    })
    target_series = pd.Series(target, index=row_numbers, name=config.TARGET_NAME)
    target_series[rows["status"].to_numpy() != USABLE] = np.nan

    usable = rows["status"] == USABLE
    issue_counts: dict[str, dict[str, int]] = {}
    for d in issues:
        issue_counts.setdefault(d["column"], {}).setdefault(d["problem"], 0)
        issue_counts[d["column"]][d["problem"]] += 1
    report = {
        "mode": mode,
        "columns": mapping.report,
        "rows": {
            "total": int(n),
            "usable": int(usable.sum()),
            "blocked": int((rows["status"] == BLOCKED).sum()),
            "duplicates_dropped": int((rows["status"] == DUPLICATE_DROPPED).sum()),
            "target_excluded": int((rows["status"] == TARGET_EXCLUDED).sum()),
            "blocked_missing_essential_hb": int(rows["reasons"].str.contains("missing essential hemoglobin").sum()),
            "blocked_invalid_values": int(rows["reasons"].str.contains("invalid value").sum()),
            "blocked_insufficient_information": int(rows["reasons"].str.contains("insufficient information").sum()),
            "conflicting_patient_ids": conflicting_ids,
            "warned_high_imputation": int(rows["warnings"].str.contains("more than").sum()),
        },
        "cells": {
            "missing_by_input": {c: int(v) for c, v in inputs.isna().sum().items() if v},
            "invalid_by_input": issue_counts,
            "n_invalid_cells": len(issues),
            "invalid_cells": issues[:MAX_LISTED_CELL_ISSUES],
            "invalid_cells_truncated": len(issues) > MAX_LISTED_CELL_ISSUES,
        },
        "rules": {
            "essential_inputs": list(ESSENTIAL_INPUTS),
            "imputation_warn_fraction": config.IMPUTATION_WARN_FRACTION,
            "insufficient_information_fraction": config.INSUFFICIENT_INFO_FRACTION,
            "numeric_limits": "app.input_limits.NUMERIC_LIMITS (API plausibility limits)",
            "target_definition": f"{config.TARGET_SOURCE_COLUMN} < {config.HB_THRESHOLD_G_DL} g/dL; never imputed",
        },
    }
    if mode == LABELLED:
        counts = pd.Series(target_status).value_counts().to_dict()
        report["target"] = {"status_counts": {str(k): int(v) for k, v in counts.items()},
                            "reference_column_present": config.TARGET_REFERENCE_COLUMN in col_of,
                            "usable_positives": int(np.nansum(target_series.to_numpy())),
                            "usable_negatives": int((target_series == 0).sum())}
    if n and not usable.any():
        errors.append("no usable rows remain after validation")
    report["errors"] = errors
    return DatasetValidation(mode=mode, inputs=inputs, patient_ids=pd.Series(ids, index=row_numbers, name=config.ID_COLUMN),
                             target=target_series, rows=rows, report=report, errors=errors)
