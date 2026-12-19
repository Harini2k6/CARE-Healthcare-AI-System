"""Evaluate the five trained CARE pipelines on the untouched test split.

Run from the backend directory (after `python -m care_ml.train`):
    python -m care_ml.evaluate

For every model, at the default 0.50 threshold and at the operating threshold chosen in training:
accuracy, precision, recall, F1, F2, ROC-AUC and the confusion matrix (TN, FP, FN, TP).
Also evaluates the clinical reference rule (Hb T3 < 11.0 g/dL; a comparison, not a model) and
analyses false negatives. The test set is used here only - never in training or threshold choice.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, fbeta_score, precision_score,
                             recall_score, roc_auc_score, roc_curve)

from . import config
from .model_registry import MODEL_KEYS, MODEL_SPECS, load_model, load_split

METRIC_NAMES = ("accuracy", "precision", "recall", "f1", "f2", "roc_auc")
REFERENCE_KEY = "clinical_rule_hb_t3_lt_11"
REFERENCE_NAME = "Clinical rule: Hb T3 < 11.0 g/dL (reference)"


def compute_metrics(y_true, score, threshold: float) -> dict:
    """All seven required outputs. `score` is a probability (or any score where higher = more risk)."""
    y_true = np.asarray(y_true).astype(int)
    score = np.asarray(score, dtype=float)
    y_pred = (score >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "f2": float(fbeta_score(y_true, y_pred, beta=2, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, score)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "n": int(len(y_true)), "n_predicted_positive": int(y_pred.sum()),
    }


def _flat(model_key: str, display: str, kind: str, threshold_type: str, m: dict) -> dict:
    row = {"model_key": model_key, "model": display, "kind": kind, "threshold_type": threshold_type,
           "threshold": m["threshold"]}
    row.update({k: m[k] for k in METRIC_NAMES})
    row.update({k.upper(): v for k, v in m["confusion_matrix"].items()})
    row["n_predicted_positive"] = m["n_predicted_positive"]
    row["disclaimer"] = config.DISCLAIMER
    return row


def false_negative_analysis(test_ids: pd.Series, y: pd.Series, preds: dict[str, np.ndarray],
                            probas: dict[str, np.ndarray], context: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Who is missed, at the operating threshold. `context` holds post-hoc descriptors (reporting only)."""
    ctx = context.set_index(config.ID_COLUMN).loc[test_ids]
    positives = (y.to_numpy() == 1)
    summary: dict[str, object] = {}
    rows = []
    for key, pred in preds.items():
        fn_mask = positives & (pred == 0)
        fn_ctx = ctx.loc[fn_mask]
        pos_ctx = ctx.loc[positives]
        entry = {
            "fn": int(fn_mask.sum()), "positives": int(positives.sum()),
            "miss_rate": float(fn_mask.sum() / positives.sum()),
            "fn_postpartum_hb_median": float(fn_ctx["postpartum_hemoglobin"].median()) if len(fn_ctx) else None,
            "fn_near_threshold_9_5_to_9_9": int(fn_ctx["postpartum_hemoglobin"].between(9.5, 9.9).sum()),
            "fn_moderate_or_worse_lt_9_0": int((fn_ctx["postpartum_hemoglobin"] < 9.0).sum()),
            "fn_hb_t3_median": float(fn_ctx["hemoglobin_third_trimester"].median()) if len(fn_ctx) else None,
            "fn_hb_t3_ge_11": int((fn_ctx["hemoglobin_third_trimester"] >= 11.0).sum()),
            "fn_by_delivery_type": fn_ctx["delivery_type"].value_counts().to_dict(),
            "miss_rate_by_delivery_type": {
                d: float(((pos_ctx["delivery_type"] == d) & ~pd.Series(pred[positives] == 1, index=pos_ctx.index)).sum()
                         / max((pos_ctx["delivery_type"] == d).sum(), 1))
                for d in sorted(pos_ctx["delivery_type"].unique())},
        }
        if key in probas:
            entry["fn_probability_median"] = float(np.median(probas[key][fn_mask])) if fn_mask.any() else None
        summary[key] = entry
        for pos in np.flatnonzero(fn_mask):
            pid = test_ids.iloc[pos]
            r = ctx.loc[pid]
            rows.append({"model_key": key, config.ID_COLUMN: pid,
                         "probability": float(probas[key][pos]) if key in probas else None,
                         "postpartum_hemoglobin": float(r["postpartum_hemoglobin"]),
                         "hemoglobin_third_trimester": float(r["hemoglobin_third_trimester"]),
                         "delivery_type": r["delivery_type"]})
    ml_keys = [k for k in preds if k in MODEL_KEYS and k != "dummy"]
    fn_sets = {k: set(test_ids[positives & (preds[k] == 0)]) for k in ml_keys}
    shared = set.intersection(*fn_sets.values()) if fn_sets else set()
    summary["overlap"] = {
        "models_compared": ml_keys,
        "missed_by_all_four_ml_models": len(shared),
        "missed_by_any_ml_model": len(set.union(*fn_sets.values())) if fn_sets else 0,
        "shared_fn_postpartum_hb_median": float(ctx.loc[list(shared), "postpartum_hemoglobin"].median()) if shared else None,
        "shared_fn_delivery_type": ctx.loc[list(shared), "delivery_type"].value_counts().to_dict() if shared else {},
    }
    return summary, pd.DataFrame(rows)


def load_context_for_reporting() -> pd.DataFrame:
    """Post-hoc descriptors for false-negative analysis only (never model inputs)."""
    from .data import load_dataset
    raw = load_dataset()
    return raw[[config.ID_COLUMN, "postpartum_hemoglobin", "hemoglobin_third_trimester", "delivery_type"]]


def run(models_dir: Path = config.MODELS_DIR, results_dir: Path = config.RESULTS_DIR,
        test_csv: Path = config.TEST_CSV, context: pd.DataFrame | None = None) -> dict:
    results_dir.mkdir(parents=True, exist_ok=True)
    X_test, y_test, ids = load_split(test_csv)
    training = json.loads((results_dir / "training_summary.json").read_text(encoding="utf-8"))

    rows, nested, probas, op_preds, roc = [], {}, {}, {}, {}
    predictions = pd.DataFrame({config.ID_COLUMN: ids, "y_true": y_test})
    for key in MODEL_KEYS:
        pipeline, meta = load_model(key, models_dir)
        proba = pipeline.predict_proba(X_test)[:, 1]
        op_t = meta["operating_threshold"]["threshold"]
        m_default = compute_metrics(y_test, proba, config.DEFAULT_THRESHOLD)
        m_op = compute_metrics(y_test, proba, op_t)
        nested[key] = {"model": MODEL_SPECS[key].display_name, "kind": "ml_model",
                       "default_threshold": m_default, "operating_threshold": m_op,
                       "cv_roc_auc_mean": meta["cv"]["roc_auc_mean"], "cv_roc_auc_std": meta["cv"]["roc_auc_std"],
                       "best_params": meta["best_params"],
                       "oof_operating_metrics": meta["operating_threshold"]["oof_metrics"]}
        rows += [_flat(key, MODEL_SPECS[key].display_name, "ml_model", "default_0.50", m_default),
                 _flat(key, MODEL_SPECS[key].display_name, "ml_model", "operating", m_op)]
        probas[key], op_preds[key] = proba, (proba >= op_t).astype(int)
        predictions[f"proba_{key}"] = proba
        predictions[f"pred_{key}"] = op_preds[key]
        fpr, tpr, thr = roc_curve(y_test, proba)
        roc[key] = {"fpr": fpr.round(5).tolist(), "tpr": tpr.round(5).tolist(), "auc": m_op["roc_auc"]}

    # Clinical reference rule (binary decision; not a model, not tuned)
    rule_pred = (X_test[config.REFERENCE_RULE_FEATURE] < config.REFERENCE_RULE_THRESHOLD_G_DL).astype(int).to_numpy()
    m_rule = compute_metrics(y_test, rule_pred, 0.5)
    m_rule["rule"] = f"{config.REFERENCE_RULE_FEATURE} < {config.REFERENCE_RULE_THRESHOLD_G_DL}"
    m_rule["roc_auc_note"] = "ROC-AUC of the binary rule decision = (sensitivity + specificity) / 2"
    nested[REFERENCE_KEY] = {"model": REFERENCE_NAME, "kind": "clinical_reference_rule", "operating_threshold": m_rule}
    rows.append(_flat(REFERENCE_KEY, REFERENCE_NAME, "clinical_reference_rule", "rule", m_rule))
    op_preds[REFERENCE_KEY] = rule_pred
    predictions[f"pred_{REFERENCE_KEY}"] = rule_pred

    if context is None:
        context = load_context_for_reporting()
    fn_summary, fn_rows = false_negative_analysis(ids, y_test, op_preds, probas, context)

    metrics_df = pd.DataFrame(rows)
    comparison = _comparison_table(nested)
    summary = _comparison_summary(nested, training, fn_summary)

    metrics_df.to_csv(results_dir / "metrics.csv", index=False)
    comparison.to_csv(results_dir / "model_comparison.csv", index=False)
    predictions.to_csv(results_dir / "test_predictions.csv", index=False)
    fn_rows.to_csv(results_dir / "false_negatives.csv", index=False)
    stamp = {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "disclaimer": config.DISCLAIMER, "test_set": {"n": int(len(y_test)), "positives": int(y_test.sum())}}
    _dump(results_dir / "metrics.json", {**stamp, "metrics": nested})
    _dump(results_dir / "confusion_matrices.json", {**stamp, "confusion_matrices": {
        k: {t: v[t]["confusion_matrix"] for t in ("default_threshold", "operating_threshold") if t in v}
        for k, v in nested.items()}})
    _dump(results_dir / "roc_curves.json", {**stamp, "roc_curves": roc})
    _dump(results_dir / "false_negative_analysis.json", {**stamp, "operating_threshold_fn_analysis": fn_summary})
    _dump(results_dir / "comparison_summary.json", {**stamp, **summary})
    _dump(results_dir / "class_distribution.json", {**stamp, **_class_distribution(training, y_test)})
    print(comparison.drop(columns=["disclaimer"]).to_string(index=False))
    print(f"\nRecommended model (selected on training CV only): {summary['recommended_model']['model']}")
    print(config.DISCLAIMER)
    return {"metrics": nested, "summary": summary, "fn": fn_summary}


def _comparison_table(nested: dict) -> pd.DataFrame:
    rows = []
    for key, v in nested.items():
        op = v["operating_threshold"]
        row = {"model_key": key, "model": v["model"], "kind": v["kind"],
               "cv_roc_auc_mean": v.get("cv_roc_auc_mean"), "operating_threshold": op["threshold"]}
        for prefix, m in (("op", op), ("default", v.get("default_threshold"))):
            for name in METRIC_NAMES:
                row[f"{prefix}_{name}"] = m[name] if m else None
            for c in ("tn", "fp", "fn", "tp"):
                row[f"{prefix}_{c.upper()}"] = m["confusion_matrix"][c] if m else None
        row["disclaimer"] = config.DISCLAIMER
        rows.append(row)
    return pd.DataFrame(rows)


def _comparison_summary(nested: dict, training: dict, fn_summary: dict) -> dict:
    ml = {k: v for k, v in nested.items() if v["kind"] == "ml_model"}

    def best(metric: str, kind: str = "operating_threshold", lower_is_better: bool = False) -> dict:
        vals = {k: v[kind][metric] for k, v in ml.items()}
        top = (min if lower_is_better else max)(vals.values())
        winners = [k for k, x in vals.items() if np.isclose(x, top)]
        return {"value": top, "models": [nested[k]["model"] for k in winners], "keys": winners}

    fn_counts = {k: nested[k]["operating_threshold"]["confusion_matrix"]["fn"] for k in ml}
    return {
        "note": ("'best_on_test' entries describe test results and were not used to choose any model. "
                 "The recommended model was selected using training cross-validation only."),
        "best_on_test": {
            "roc_auc": best("roc_auc"), "recall_operating": best("recall"), "f1_operating": best("f1"),
            "f2_operating": best("f2"),
            "f1_default": best("f1", "default_threshold"), "recall_default": best("recall", "default_threshold"),
            "f2_default": best("f2", "default_threshold"),
            "fewest_false_negatives_operating": {
                "value": min(fn_counts.values()),
                "models": [nested[k]["model"] for k, n in fn_counts.items() if n == min(fn_counts.values())]},
        },
        "false_negatives_operating": {nested[k]["model"]: n for k, n in fn_counts.items()},
        "false_negatives_default": {nested[k]["model"]: nested[k]["default_threshold"]["confusion_matrix"]["fn"]
                                    for k in ml},
        "reference_rule_false_negatives": nested[REFERENCE_KEY]["operating_threshold"]["confusion_matrix"]["fn"],
        "recommended_model": training["recommended_model"],
        "fn_overlap": fn_summary.get("overlap", {}),
    }


def _class_distribution(training: dict, y_test: pd.Series) -> dict:
    tr = training["train_set"]
    return {"pie_chart_class_distribution": {
        "all": {"anemic": tr["positives"] + int(y_test.sum()),
                "not_anemic": tr["n"] - tr["positives"] + int((y_test == 0).sum())},
        "train": {"anemic": tr["positives"], "not_anemic": tr["n"] - tr["positives"]},
        "test": {"anemic": int(y_test.sum()), "not_anemic": int((y_test == 0).sum())},
        "label_rule": f"postpartum_hemoglobin < {config.HB_THRESHOLD_G_DL} g/dL"}}


def _dump(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)),
                    encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CARE Phase 4 evaluation on the held-out test split")
    parser.add_argument("--models-dir", type=Path, default=config.MODELS_DIR)
    parser.add_argument("--results-dir", type=Path, default=config.RESULTS_DIR)
    args = parser.parse_args(argv)
    run(args.models_dir, args.results_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
