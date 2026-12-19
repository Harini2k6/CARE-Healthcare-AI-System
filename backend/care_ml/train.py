"""Train and tune the five approved CARE classifiers on the training split only.

Run from the backend directory (after `python -m care_ml.prepare`):
    python -m care_ml.train

For each model:
  1. GridSearchCV over Pipeline(preprocess + classifier) with RepeatedStratifiedKFold 5x5, scoring ROC-AUC.
     Preprocessing is refitted inside every fold. Refit of the best configuration uses the full training split.
  2. Out-of-fold (OOF) probabilities for the best configuration on the same 5x5 folds, averaged over
     the 5 repeats, so every training patient gets a probability from models that never saw them.
  3. Operating threshold = highest threshold whose OOF recall >= 0.90 (same rule for all five models).
  4. Save the fitted pipeline (joblib) + metadata (JSON).
The test split is never read by this module.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.exceptions import ConvergenceWarning
from sklearn.model_selection import GridSearchCV, RepeatedStratifiedKFold

from . import __version__, config, schema
from .evaluate import compute_metrics
from .model_registry import MODEL_KEYS, MODEL_SPECS, build_pipeline, load_split, save_model
from .preprocessing import make_cv

# Interpretability-first order used only to break ties in model recommendation.
SIMPLICITY_ORDER = ("logistic_regression", "decision_tree", "random_forest", "bagging")


def _log(msg: str) -> None:
    print(f"[care.train] {msg}", flush=True)


def select_threshold(y_true, proba, target_recall: float = config.TARGET_RECALL) -> dict:
    """Highest threshold t such that recall(proba >= t) >= target_recall on the given (training OOF) data.

    If no threshold reaches the target, the threshold giving the highest achievable recall is returned
    and `target_met` is False.
    """
    y = np.asarray(y_true).astype(int)
    p = np.asarray(proba, dtype=float)
    n_pos = int(y.sum())
    if n_pos == 0:
        raise ValueError("no positive cases; recall undefined")
    candidates = np.unique(p)[::-1]                      # descending
    recalls = np.array([((p >= t) & (y == 1)).sum() / n_pos for t in candidates])
    ok = np.flatnonzero(recalls >= target_recall)
    if ok.size:
        idx, met = ok[0], True                           # first (= highest) threshold meeting the target
    else:
        idx, met = int(np.argmax(recalls)), False
    t = float(candidates[idx])
    m = compute_metrics(y, p, t)
    return {"threshold": t, "target_recall": target_recall, "target_met": met,
            "oof_recall": m["recall"], "oof_metrics": m,
            "rule": "highest threshold with out-of-fold training recall >= target"}


def oof_probabilities(estimator, X: pd.DataFrame, y: pd.Series, cv) -> tuple[np.ndarray, list[float]]:
    """Average out-of-fold P(anemia) over all CV repeats; also returns per-fold ROC-AUC."""
    from sklearn.metrics import roc_auc_score
    total = np.zeros(len(X))
    count = np.zeros(len(X))
    fold_auc = []
    for train_idx, val_idx in cv.split(X, y):
        model = clone(estimator).fit(X.iloc[train_idx], y.iloc[train_idx])
        p = model.predict_proba(X.iloc[val_idx])[:, 1]
        total[val_idx] += p
        count[val_idx] += 1
        fold_auc.append(float(roc_auc_score(y.iloc[val_idx], p)))
    if (count == 0).any():
        raise RuntimeError("some training rows received no out-of-fold prediction")
    return total / count, fold_auc


def train_one(key: str, X: pd.DataFrame, y: pd.Series, cv, n_jobs: int = -1,
              param_grid: dict | None = None) -> tuple[object, dict, np.ndarray]:
    spec = MODEL_SPECS[key]
    grid = param_grid if param_grid is not None else spec.param_grid
    t0 = time.time()
    search = GridSearchCV(build_pipeline(key), grid, scoring="roc_auc", cv=cv, n_jobs=n_jobs,
                          refit=True, error_score="raise", return_train_score=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=ConvergenceWarning)
        search.fit(X, y)
        best = search.best_estimator_
        oof, fold_auc = oof_probabilities(clone(best), X, y, cv)
    i = search.best_index_
    threshold = select_threshold(y, oof)
    result = {
        "model_key": key, "model": spec.display_name,
        "best_params": {k.replace("classifier__", ""): (v if not isinstance(v, np.generic) else v.item())
                        for k, v in search.best_params_.items()},
        "param_grid": {k.replace("classifier__", ""): v for k, v in grid.items()},
        "n_candidates": len(search.cv_results_["params"]),
        "cv": {"scheme": f"RepeatedStratifiedKFold({cv.cvargs['n_splits']}x{cv.n_repeats}, seed={cv.random_state})"
               if isinstance(cv, RepeatedStratifiedKFold) else str(cv),
               "n_folds": int(search.n_splits_),
               "roc_auc_mean": float(search.cv_results_["mean_test_score"][i]),
               "roc_auc_std": float(search.cv_results_["std_test_score"][i])},
        "oof": {"roc_auc_pooled": float(compute_metrics(y, oof, 0.5)["roc_auc"]),
                "fold_roc_auc_mean": float(np.mean(fold_auc)),
                "default_threshold_metrics": compute_metrics(y, oof, config.DEFAULT_THRESHOLD)},
        "operating_threshold": threshold,
        "train_seconds": round(time.time() - t0, 1),
    }
    return best, result, oof


def recommend_model(results: dict[str, dict]) -> dict:
    """Training-CV-only choice (never test data): highest mean CV ROC-AUC; models within one standard
    error of the best are treated as equivalent, then highest OOF F2 at the operating threshold, then
    the simpler model. The Dummy baseline is not eligible."""
    eligible = {k: r for k, r in results.items() if k != "dummy"}
    if not eligible:
        return {"model_key": None, "model": None, "rule": "no eligible model"}
    best_key = max(eligible, key=lambda k: eligible[k]["cv"]["roc_auc_mean"])
    best = eligible[best_key]["cv"]
    se = best["roc_auc_std"] / np.sqrt(best.get("n_folds", 25) or 25)
    tied = [k for k, r in eligible.items() if r["cv"]["roc_auc_mean"] >= best["roc_auc_mean"] - se]
    order = {k: i for i, k in enumerate(SIMPLICITY_ORDER)}
    chosen = sorted(tied, key=lambda k: (-eligible[k]["operating_threshold"]["oof_metrics"]["f2"],
                                         order.get(k, 99)))[0]
    return {"model_key": chosen, "model": MODEL_SPECS[chosen].display_name,
            "equivalent_by_cv_roc_auc": [MODEL_SPECS[k].display_name for k in tied],
            "one_standard_error": float(se),
            "rule": ("highest mean CV ROC-AUC (training only); models within 1 SE treated as equivalent; "
                     "tie-break: highest out-of-fold F2 at operating threshold, then simplicity")}


def _ids_digest(ids: pd.Series) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def run(models: tuple[str, ...] = MODEL_KEYS, train_csv: Path = config.TRAIN_CSV,
        models_dir: Path = config.MODELS_DIR, results_dir: Path = config.RESULTS_DIR,
        fast: bool = False, n_jobs: int = -1) -> dict:
    """Train the requested models. `fast=True` (tests only) uses one grid point and 2-fold CV."""
    X, y, ids = load_split(train_csv)
    if tuple(X.columns) != schema.MODEL_FEATURES:
        raise AssertionError("training data must have exactly the approved model features, in schema order")
    cv = RepeatedStratifiedKFold(n_splits=2, n_repeats=1, random_state=config.RANDOM_SEED) if fast else make_cv()
    _log(f"training on {len(X)} rows ({int(y.sum())} anemic) | CV {cv} | models: {', '.join(models)}")

    results, oof_table = {}, pd.DataFrame({config.ID_COLUMN: ids, "y_true": y})
    for key in models:
        grid = ({k: v[:1] for k, v in MODEL_SPECS[key].param_grid.items()} if fast else None)
        best, result, oof = train_one(key, X, y, cv, n_jobs=n_jobs, param_grid=grid)
        oof_table[f"oof_proba_{key}"] = oof
        thr = result["operating_threshold"]
        _log(f"{result['model']:<20} CV ROC-AUC {result['cv']['roc_auc_mean']:.4f} +/- {result['cv']['roc_auc_std']:.4f} | "
             f"threshold {thr['threshold']:.4f} (OOF recall {thr['oof_recall']:.3f}, "
             f"precision {thr['oof_metrics']['precision']:.3f}) | {result['best_params']} | {result['train_seconds']}s")
        metadata = {
            **result,
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "care_ml_version": __version__, "sklearn_version": sklearn.__version__,
            "random_seed": config.RANDOM_SEED, "fast_mode": fast,
            "scenario": "B - after Consultation 6 (34-36 weeks), before delivery",
            "target": f"{config.TARGET_SOURCE_COLUMN} < {config.HB_THRESHOLD_G_DL} g/dL",
            "input_features": list(schema.MODEL_FEATURES),
            "train_rows": int(len(X)), "train_positives": int(y.sum()),
            "train_patient_ids_sha256": _ids_digest(ids),
            "threshold_source": "out-of-fold predictions on the training split only",
            "usage": "pipeline.predict_proba(build_feature_frame(records))[:, 1] >= operating_threshold.threshold",
            "disclaimer": config.DISCLAIMER,
        }
        save_model(key, best, metadata, models_dir)
        results[key] = metadata

    recommendation = recommend_model(results)
    results_dir.mkdir(parents=True, exist_ok=True)
    oof_table.to_csv(results_dir / "oof_predictions_train.csv", index=False)
    summary = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disclaimer": config.DISCLAIMER, "fast_mode": fast,
        "train_set": {"n": int(len(X)), "positives": int(y.sum()), "patient_ids_sha256": _ids_digest(ids)},
        "target_recall": config.TARGET_RECALL,
        "models": {k: {kk: r[kk] for kk in ("model", "best_params", "cv", "oof", "operating_threshold",
                                              "n_candidates", "train_seconds")} for k, r in results.items()},
        "recommended_model": recommendation,
    }
    (results_dir / "training_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    pd.DataFrame([{"model_key": k, "model": r["model"], "cv_roc_auc_mean": r["cv"]["roc_auc_mean"],
                   "cv_roc_auc_std": r["cv"]["roc_auc_std"],
                   "operating_threshold": r["operating_threshold"]["threshold"],
                   "oof_recall": r["operating_threshold"]["oof_metrics"]["recall"],
                   "oof_precision": r["operating_threshold"]["oof_metrics"]["precision"],
                   "oof_f2": r["operating_threshold"]["oof_metrics"]["f2"],
                   "best_params": json.dumps(r["best_params"]), "train_seconds": r["train_seconds"],
                   "disclaimer": config.DISCLAIMER} for k, r in results.items()]
                 ).to_csv(results_dir / "training_summary.csv", index=False)

    index = {"disclaimer": config.DISCLAIMER, "recommended_model": recommendation,
             "models": {k: {"file": f"{k}.joblib", "metadata": f"{k}_metadata.json",
                            "display_name": r["model"],
                            "operating_threshold": r["operating_threshold"]["threshold"]}
                        for k, r in results.items()},
             "input": "DataFrame with the 77 features listed in feature_schema.json (build with "
                      "care_ml.features.build_feature_frame)"}
    (models_dir / "model_index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    schema_src = Path(train_csv).parent / "feature_schema.json"
    if schema_src.exists():
        (models_dir / "feature_schema.json").write_text(schema_src.read_text(encoding="utf-8"), encoding="utf-8")
    _log(f"recommended (training CV only): {recommendation['model']}")
    _log(config.DISCLAIMER)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CARE Phase 4 training (training split only)")
    parser.add_argument("--models", nargs="+", choices=MODEL_KEYS, default=list(MODEL_KEYS))
    parser.add_argument("--n-jobs", type=int, default=-1)
    args = parser.parse_args(argv)
    run(tuple(args.models), n_jobs=args.n_jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
