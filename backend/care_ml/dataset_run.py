"""Isolated runs on uploaded datasets: labelled training/evaluation and unlabelled prediction.

Every run writes only inside its own folder, backend/runs/<run_id>/{input,processed,models,results}.
The baseline dataset, backend/data/processed, backend/models, backend/results and the documentation
are never written (a guard refuses any run folder that overlaps them).

Labelled run (train_labelled_dataset):
  validate + map -> data-quality report -> target (postpartum Hb < 10.0 g/dL, never imputed) ->
  exclude unusable rows -> class-count check -> stratified 75/25 split by patient id ->
  the five approved algorithms with the existing grids and pipelines (preprocessing refitted in every
  CV fold, training split only) -> out-of-fold threshold (recall >= 0.90) -> all five scored on the
  same held-out test rows -> ranking.
  Recommended model = best cross-validation ranking: out-of-fold F2 at the operating threshold, then
  mean CV ROC-AUC, then out-of-fold recall. Dummy is never eligible. A separate test-set ranking (same
  keys, test metrics) is reported for information only and is never used for selection.

Unlabelled run (predict_unlabelled_dataset):
  validate + map -> predictions from saved (baseline) models for usable rows; metrics_available=False.
"""

from __future__ import annotations

import json
import math
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import RepeatedStratifiedKFold

from . import __version__, config, schema
from .dataset_validation import LABELLED, UNLABELLED, DatasetValidation, read_table, validate_records
from .evaluate import METRIC_NAMES, compute_metrics
from .features import build_feature_frame
from .model_registry import MODEL_KEYS, MODEL_SPECS, load_model, load_split, save_model
from .preprocessing import make_cv
from .splitting import stratified_split
from .train import train_one

RANKING_KEYS = ("f2", "roc_auc", "recall")
NOT_ELIGIBLE = ("dummy",)
NO_METRICS_EXPLANATION = (
    "This dataset has no postpartum hemoglobin outcome, so the true class of each patient is unknown. "
    "Accuracy, precision, recall, F1, F2 and ROC-AUC compare predictions with known outcomes and cannot "
    "be calculated; no model can be called best on this data.")
SUBDIRS = ("input", "processed", "models", "results")


class DatasetRunError(RuntimeError):
    """The run could not proceed. `run_dir` holds the reports written so far."""

    def __init__(self, message: str, run_dir: Path | None = None, report: dict | None = None):
        super().__init__(message)
        self.run_dir = run_dir
        self.report = report or {}


# ------------------------------------------------------------------------------------------------
# Run folders
# ------------------------------------------------------------------------------------------------
def protected_paths() -> tuple[Path, ...]:
    return tuple(p.resolve() for p in (config.DATASET_PATH.parent, config.PROCESSED_DIR.parent, config.MODELS_DIR,
                                       config.RESULTS_DIR, config.DOCUMENTATION_DIR))


def _overlaps(a: Path, b: Path) -> bool:
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def create_run_dir(runs_root: Path = config.RUNS_DIR, kind: str = "run") -> tuple[str, Path]:
    """Create a new, empty run folder with input/processed/models/results. Never reuses a folder."""
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{kind}_{uuid.uuid4().hex[:8]}"
    run_dir = (Path(runs_root) / run_id).resolve()
    for p in protected_paths():
        if _overlaps(run_dir, p):
            raise DatasetRunError(f"refusing to create a run folder that overlaps protected path {p}")
    run_dir.mkdir(parents=True, exist_ok=False)
    for sub in SUBDIRS:
        (run_dir / sub).mkdir()
    return run_id, run_dir


def open_run_dir(runs_root: Path, kind: str, run_dir: str | Path | None = None) -> tuple[str, Path]:
    """Use a run folder made earlier by create_run_dir (e.g. by the API, to return its id at once),
    or create a new one. A given folder must be an empty, freshly created run folder."""
    if run_dir is None:
        return create_run_dir(runs_root, kind)
    run_dir = Path(run_dir).resolve()
    for p in protected_paths():
        if _overlaps(run_dir, p):
            raise DatasetRunError(f"refusing to use a run folder that overlaps protected path {p}")
    if not all((run_dir / sub).is_dir() for sub in SUBDIRS) or any(any((run_dir / sub).iterdir()) for sub in SUBDIRS):
        raise DatasetRunError("run folder must be a new, empty run folder from create_run_dir")
    return run_dir.name, run_dir


def _dump(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, default=_json_default), encoding="utf-8")


def _json_default(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(type(o).__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stage_input(source: Path, run_dir: Path, aliases: dict | None, sheet: str | None) -> tuple[Path, pd.DataFrame]:
    source = Path(source)
    staged = run_dir / "input" / source.name
    shutil.copy2(source, staged)
    _dump(run_dir / "input" / "column_aliases.json", aliases or {})
    return staged, read_table(staged, sheet)


def _write_quality(run_dir: Path, v: DatasetValidation) -> None:
    _dump(run_dir / "processed" / "data_quality_report.json", v.report)
    v.rows.to_csv(run_dir / "processed" / "row_status.csv", index=False)


# ------------------------------------------------------------------------------------------------
# Ranking
# ------------------------------------------------------------------------------------------------
def rank_models(scores: dict[str, dict], basis: str) -> list[dict]:
    """Rank by F2, then ROC-AUC, then recall (all descending). Dummy is listed but never eligible.
    `scores[key]` holds f2, roc_auc and recall. Exact ties on all three keep the registry order and are
    flagged in `exact_tie_with`."""
    order = {k: i for i, k in enumerate(MODEL_KEYS)}
    sort_key = lambda k: (*(-float(scores[k][m]) for m in RANKING_KEYS), order.get(k, 99))  # noqa: E731
    eligible = sorted((k for k in scores if k not in NOT_ELIGIBLE), key=sort_key)
    ranking = []
    for i, k in enumerate(eligible, start=1):
        ties = [o for o in eligible if o != k and all(scores[o][m] == scores[k][m] for m in RANKING_KEYS)]
        ranking.append({"rank": i, "model_key": k, "model": MODEL_SPECS[k].display_name, "eligible": True,
                        **{m: float(scores[k][m]) for m in RANKING_KEYS}, "exact_tie_with": ties, "basis": basis})
    for k in sorted((k for k in scores if k in NOT_ELIGIBLE), key=sort_key):
        ranking.append({"rank": None, "model_key": k, "model": MODEL_SPECS[k].display_name, "eligible": False,
                        **{m: float(scores[k][m]) for m in RANKING_KEYS}, "exact_tie_with": [], "basis": basis,
                        "note": "chance-level baseline; never eligible to be recommended"})
    return ranking


# ------------------------------------------------------------------------------------------------
# Labelled run
# ------------------------------------------------------------------------------------------------
def min_rows_per_class(n_splits: int, test_size: float = config.TEST_SIZE) -> int:
    """Smallest class size that leaves >= n_splits rows in training and >= 1 in the test split."""
    return math.ceil(n_splits / (1 - test_size)) + 1


def _cv(fast: bool) -> RepeatedStratifiedKFold:
    if fast:
        return RepeatedStratifiedKFold(n_splits=2, n_repeats=1, random_state=config.RANDOM_SEED)
    return make_cv()


def train_labelled_dataset(source: str | Path, aliases: dict[str, str] | None = None,
                           runs_root: str | Path = config.RUNS_DIR, sheet: str | None = None,
                           fast: bool = False, n_jobs: int = -1, run_dir: str | Path | None = None) -> dict:
    """Validate, split, train and evaluate the five models on an uploaded labelled dataset.

    `fast=True` (tests only) uses the first grid point and 2-fold CV, as train.run does.
    Returns the run summary (also saved as results/run_summary.json). Raises DatasetRunError if the
    data cannot be used; the reports written so far stay in the run folder.
    """
    run_id, run_dir = open_run_dir(Path(runs_root), "labelled", run_dir)
    summary: dict = {"run_id": run_id, "run_dir": str(run_dir), "mode": LABELLED, "created_utc": _now(),
                     "source_file": Path(source).name, "fast_mode": fast, "disclaimer": config.DISCLAIMER}

    def fail(message: str, report: dict | None = None):
        summary.update(status="failed", error=message)
        _dump(run_dir / "results" / "run_summary.json", summary)
        raise DatasetRunError(message, run_dir, report)

    _, raw = _stage_input(Path(source), run_dir, aliases, sheet)
    v = validate_records(raw, aliases, mode=LABELLED)
    _write_quality(run_dir, v)
    summary["data_quality"] = {"rows": v.report["rows"], "target": v.report.get("target"),
                               "columns": v.report["columns"], "errors": v.errors}
    if not v.ok:
        fail("dataset validation failed: " + " | ".join(v.errors), v.report)

    usable = v.usable_mask.to_numpy()
    inputs = v.inputs.loc[usable]
    y_all = v.target.loc[usable].astype(int)
    ids = v.patient_ids.loc[usable]

    # Class counts and feasibility of stratified validation.
    cv = _cv(fast)
    n_splits = cv.cvargs["n_splits"]
    need = min_rows_per_class(n_splits)
    counts = {"positives": int(y_all.sum()), "negatives": int((y_all == 0).sum())}
    summary["class_counts"] = {**counts, "min_required_per_class": need, "cv_splits": n_splits}
    if min(counts.values()) < need:
        fail(f"too few rows per class for a stratified split and {n_splits}-fold CV: {counts}, need at least "
             f"{need} of each class")

    # Features (stateless, row-wise) and the stratified split by patient id.
    features = build_feature_frame(inputs)
    if tuple(features.columns) != schema.MODEL_FEATURES:
        fail("feature frame does not match the approved feature schema")
    leaked = set(features.columns) & (set(schema.LEAKAGE_COLUMNS) | {config.TARGET_NAME})
    if leaked:
        fail(f"leakage columns reached the feature frame: {sorted(leaked)}")
    split = stratified_split(ids.reset_index(drop=True), y_all.reset_index(drop=True))
    table = features.reset_index(drop=True)
    table.insert(0, config.ID_COLUMN, ids.to_numpy())
    table[config.TARGET_NAME] = y_all.to_numpy()
    is_test = (split["split"] == "test").to_numpy()
    processed = run_dir / "processed"
    table.loc[~is_test].to_csv(processed / "train.csv", index=False)
    table.loc[is_test].to_csv(processed / "test.csv", index=False)
    split.to_csv(processed / "split_assignments.csv", index=False)
    _dump(processed / "feature_schema.json", {"model_features": list(schema.MODEL_FEATURES),
                                              "input_columns": list(schema.REQUIRED_INPUT_COLUMNS),
                                              "target": config.TARGET_NAME})

    X_tr, y_tr, id_tr = load_split(processed / "train.csv")
    X_te, y_te, id_te = load_split(processed / "test.csv")
    if set(id_tr) & set(id_te):
        fail("train and test splits share patient ids")
    for name, yy in (("train", y_tr), ("test", y_te)):
        c = np.bincount(yy, minlength=2)
        if (name == "train" and c.min() < n_splits) or c.min() < 1:
            fail(f"{name} split has too few rows of a class for validation: {c.tolist()}")
    summary["split"] = {"train": {"n": int(len(y_tr)), "positives": int(y_tr.sum())},
                        "test": {"n": int(len(y_te)), "positives": int(y_te.sum())},
                        "test_size": config.TEST_SIZE, "random_seed": config.RANDOM_SEED, "stratified_by": "target"}

    # Train the five approved models (training split only) and score them on the same test rows.
    models_dir, results_dir = run_dir / "models", run_dir / "results"
    trained, test_metrics, oof_table = {}, {}, pd.DataFrame({config.ID_COLUMN: id_tr, "y_true": y_tr})
    test_table = pd.DataFrame({config.ID_COLUMN: id_te, "y_true": y_te})
    for key in MODEL_KEYS:
        grid = {k: v[:1] for k, v in MODEL_SPECS[key].param_grid.items()} if fast else None
        best, result, oof = train_one(key, X_tr, y_tr, cv, n_jobs=n_jobs, param_grid=grid)
        threshold = result["operating_threshold"]["threshold"]
        proba = best.predict_proba(X_te.loc[:, list(schema.MODEL_FEATURES)])[:, 1]
        test_metrics[key] = {"operating_threshold": compute_metrics(y_te, proba, threshold),
                             "default_threshold": compute_metrics(y_te, proba, config.DEFAULT_THRESHOLD)}
        oof_table[f"oof_proba_{key}"] = oof
        test_table[f"proba_{key}"] = proba
        test_table[f"pred_{key}"] = (proba >= threshold).astype(int)
        metadata = {**result, "created_utc": _now(), "care_ml_version": __version__,
                    "sklearn_version": sklearn.__version__, "random_seed": config.RANDOM_SEED, "fast_mode": fast,
                    "run_id": run_id, "source_file": Path(source).name,
                    "target": f"{config.TARGET_SOURCE_COLUMN} < {config.HB_THRESHOLD_G_DL} g/dL",
                    "input_features": list(schema.MODEL_FEATURES),
                    "train_rows": int(len(X_tr)), "train_positives": int(y_tr.sum()),
                    "threshold_source": "out-of-fold predictions on the training split only",
                    "test_patient_ids": list(id_te), "disclaimer": config.DISCLAIMER}
        save_model(key, best, metadata, models_dir)
        trained[key] = metadata

    cv_scores = {k: {"f2": r["operating_threshold"]["oof_metrics"]["f2"], "roc_auc": r["cv"]["roc_auc_mean"],
                     "recall": r["operating_threshold"]["oof_metrics"]["recall"]} for k, r in trained.items()}
    test_scores = {k: {m: test_metrics[k]["operating_threshold"][m] for m in RANKING_KEYS} for k in trained}
    cv_ranking = rank_models(cv_scores, "cross-validation (training split, out-of-fold)")
    test_ranking = rank_models(test_scores, "held-out test set (reporting only)")
    winner = cv_ranking[0]
    recommendation = {
        "model_key": winner["model_key"], "model": winner["model"], "basis": "cross-validation",
        "rule": ("highest out-of-fold F2 at the operating threshold (training split only); ties broken by mean CV "
                 "ROC-AUC, then out-of-fold recall; Dummy Classifier is not eligible; the test set is not used"),
        "cv_scores": {m: winner[m] for m in RANKING_KEYS}, "exact_tie_with": winner["exact_tie_with"],
        "test_set_winner": test_ranking[0]["model_key"],
        "agrees_with_test_ranking": test_ranking[0]["model_key"] == winner["model_key"],
    }

    # Results (all inside the run folder).
    rows = []
    for k in MODEL_KEYS:
        for ttype in ("operating_threshold", "default_threshold"):
            m = test_metrics[k][ttype]
            rows.append({"model_key": k, "model": MODEL_SPECS[k].display_name, "threshold_type": ttype,
                         "threshold": m["threshold"], **{n: m[n] for n in METRIC_NAMES},
                         **{n.upper(): c for n, c in m["confusion_matrix"].items()},
                         "cv_roc_auc_mean": trained[k]["cv"]["roc_auc_mean"],
                         "oof_f2": trained[k]["operating_threshold"]["oof_metrics"]["f2"],
                         "oof_recall": trained[k]["operating_threshold"]["oof_metrics"]["recall"],
                         "eligible": k not in NOT_ELIGIBLE, "recommended": k == recommendation["model_key"]})
    pd.DataFrame(rows).to_csv(results_dir / "model_comparison.csv", index=False)
    _dump(results_dir / "metrics.json", {k: {"test": test_metrics[k], "cv": trained[k]["cv"],
                                            "oof_operating_threshold": trained[k]["operating_threshold"]}
                                        for k in MODEL_KEYS})
    _dump(results_dir / "confusion_matrices.json",
          {k: {t: test_metrics[k][t]["confusion_matrix"] for t in test_metrics[k]} for k in MODEL_KEYS})
    ranking = {"selection_basis": "cross-validation", "recommended_model": recommendation,
               "cross_validation_ranking": cv_ranking, "test_set_ranking": test_ranking,
               "note": "The test-set ranking is for information only; selecting on it would bias the test results."}
    _dump(results_dir / "ranking.json", ranking)
    test_table.to_csv(results_dir / "test_predictions.csv", index=False)
    oof_table.to_csv(results_dir / "oof_predictions_train.csv", index=False)
    _dump(models_dir / "model_index.json",
          {"run_id": run_id, "recommended_model": recommendation, "disclaimer": config.DISCLAIMER,
           "models": {k: {"file": f"{k}.joblib", "metadata": f"{k}_metadata.json",
                          "display_name": r["model"], "operating_threshold": r["operating_threshold"]["threshold"]}
                      for k, r in trained.items()}})

    summary.update(status="completed", completed_utc=_now(), recommended_model=recommendation,
                   cross_validation_ranking=cv_ranking, test_set_ranking=test_ranking,
                   test_metrics={k: test_metrics[k]["operating_threshold"] for k in MODEL_KEYS},
                   test_patient_ids_sha256=_digest(id_te))
    _dump(results_dir / "run_summary.json", summary)
    return summary


def _digest(ids) -> str:
    import hashlib
    return hashlib.sha256("\n".join(sorted(map(str, ids))).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------
# Unlabelled run
# ------------------------------------------------------------------------------------------------
def load_models_for_prediction(models_dir: Path = config.MODELS_DIR, model_keys=MODEL_KEYS,
                               allow_fast_models: bool = False) -> dict[str, tuple]:
    """Load saved CARE pipelines (read-only) with the same integrity checks as the prediction service."""
    loaded = {}
    for key in model_keys:
        if key not in MODEL_SPECS:
            raise DatasetRunError(f"unknown model {key!r}")
        pipeline, meta = load_model(key, Path(models_dir))
        if tuple(meta["input_features"]) != schema.MODEL_FEATURES:
            raise DatasetRunError(f"{key!r} was trained on a different feature list")
        if meta.get("fast_mode") and not allow_fast_models:
            raise DatasetRunError(f"{key!r} is a fast-mode (test) model")
        loaded[key] = (pipeline, float(meta["operating_threshold"]["threshold"]), meta["model"])
    return loaded


def predict_unlabelled_dataset(source: str | Path, aliases: dict[str, str] | None = None,
                               runs_root: str | Path = config.RUNS_DIR, sheet: str | None = None,
                               models_dir: str | Path = config.MODELS_DIR, model_keys=MODEL_KEYS,
                               allow_fast_models: bool = False, run_dir: str | Path | None = None) -> dict:
    """Row-wise predictions for a dataset without outcomes. No metrics and no best model."""
    run_id, run_dir = open_run_dir(Path(runs_root), "unlabelled", run_dir)
    _, raw = _stage_input(Path(source), run_dir, aliases, sheet)
    v = validate_records(raw, aliases, mode=UNLABELLED)
    _write_quality(run_dir, v)
    summary: dict = {"run_id": run_id, "run_dir": str(run_dir), "mode": UNLABELLED, "created_utc": _now(),
                     "source_file": Path(source).name, "metrics_available": False,
                     "metrics_explanation": NO_METRICS_EXPLANATION, "best_model": None,
                     "data_quality": {"rows": v.report["rows"], "columns": v.report["columns"], "errors": v.errors},
                     "disclaimer": config.DISCLAIMER}
    if v.report["columns"]["target_columns_present"]:
        summary["note"] = ("outcome columns are present but were ignored: this is prediction mode. "
                           "Use a labelled run to measure performance.")
    if not v.ok:
        summary.update(status="failed", error=" | ".join(v.errors))
        _dump(run_dir / "results" / "run_summary.json", summary)
        raise DatasetRunError("dataset validation failed: " + " | ".join(v.errors), run_dir, v.report)

    models = load_models_for_prediction(Path(models_dir), model_keys, allow_fast_models)
    out = v.rows[["row", config.ID_COLUMN, "status", "reasons", "warnings", "n_imputed", "imputed_inputs"]].copy()
    usable = v.usable_mask.to_numpy()
    features = build_feature_frame(v.inputs.loc[usable])
    for key, (pipeline, threshold, _) in models.items():
        proba = np.full(len(out), np.nan)
        pred = pd.array([pd.NA] * len(out), dtype="Int64")
        if usable.any():
            p = pipeline.predict_proba(features.loc[:, list(schema.MODEL_FEATURES)])[:, 1]
            proba[usable] = p
            pred[usable] = (p >= threshold).astype(int)
        out[f"probability_{key}"] = proba
        out[f"predicted_class_{key}"] = pred
        out[f"threshold_{key}"] = threshold
    if "dummy" in models:
        out.loc[usable, "warnings"] = out.loc[usable, "warnings"].map(
            lambda w: "; ".join(filter(None, [w, "Dummy Classifier is a chance-level baseline"])))
    out.to_csv(run_dir / "results" / "predictions.csv", index=False)
    summary.update(status="completed", completed_utc=_now(),
                   models_used={k: {"model": name, "operating_threshold": thr} for k, (_, thr, name) in models.items()},
                   models_source=("baseline (backend/models)" if Path(models_dir).resolve() == config.MODELS_DIR.resolve()
                                  else Path(models_dir).name),
                   n_predicted=int(usable.sum()), n_not_scored=int((~usable).sum()))
    _dump(run_dir / "results" / "run_summary.json", summary)
    summary["predictions"] = json.loads(out.to_json(orient="records"))
    return summary
