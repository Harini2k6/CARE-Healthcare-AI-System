"""Serves the saved Phase 4 evaluation results (backend/results/*.json). Nothing is computed or hardcoded here.

All files are read once at startup. They hold only aggregate results: per-patient files
(test_predictions.csv, false_negatives.csv, oof_predictions_train.csv) are never loaded, so no
patient identifier can reach a client.
"""

from __future__ import annotations

import json
from pathlib import Path

from care_ml import config
from care_ml.model_registry import MODEL_KEYS

from .prediction_service import public_view

REFERENCE_KEY = "clinical_rule_hb_t3_lt_11"
METRIC_NAMES = ("accuracy", "precision", "recall", "f1", "f2", "roc_auc")
RESULT_FILES = (
    "metrics.json", "confusion_matrices.json", "roc_curves.json", "false_negative_analysis.json",
    "comparison_summary.json", "class_distribution.json", "training_summary.json",
)


class ResultsLoadError(RuntimeError):
    """Raised at startup if an evaluation file is missing or incomplete."""


class ResultsStore:
    def __init__(self, results_dir: Path):
        self.files: dict[str, dict] = {}
        for name in RESULT_FILES:
            path = results_dir / name
            if not path.is_file():
                raise ResultsLoadError(f"{name} not found - run `python -m care_ml.evaluate` first")
            self.files[name.removesuffix(".json")] = public_view(json.loads(path.read_text(encoding="utf-8")))
        missing = [k for k in (*MODEL_KEYS, REFERENCE_KEY) if k not in self.files["metrics"]["metrics"]]
        if missing:
            raise ResultsLoadError(f"metrics.json lacks results for {missing}")

    # ------------------------------------------------------------------------------------------
    @property
    def _metrics(self) -> dict:
        return self.files["metrics"]["metrics"]

    @staticmethod
    def _flat(m: dict | None) -> dict | None:
        """One threshold's results: threshold, the six metrics and the confusion matrix."""
        if m is None:
            return None
        return {"threshold": m["threshold"], **{k: m[k] for k in METRIC_NAMES},
                "confusion_matrix": m["confusion_matrix"],
                "n": m.get("n"), "n_predicted_positive": m.get("n_predicted_positive")}

    def _model_entry(self, key: str) -> dict:
        m = self._metrics[key]
        return {
            "model_key": key,
            "model": m["model"],
            "kind": m["kind"],
            "cv_roc_auc_mean": m.get("cv_roc_auc_mean"),
            "cv_roc_auc_std": m.get("cv_roc_auc_std"),
            "operating_threshold": m["operating_threshold"]["threshold"],
            "operating_threshold_results": self._flat(m["operating_threshold"]),
            "default_threshold_results": self._flat(m.get("default_threshold")),
        }

    def _reference_rule(self) -> dict:
        m = self._metrics[REFERENCE_KEY]
        op = m["operating_threshold"]
        return {
            "model_key": REFERENCE_KEY,
            "name": m["model"],
            "kind": m["kind"],
            "rule": op.get("rule"),
            "note": "Clinical reference rule for comparison only; it is not one of the five models.",
            "results": self._flat(op),
            "roc_auc_note": op.get("roc_auc_note"),
        }

    def _envelope(self) -> dict:
        m = self.files["metrics"]
        return {"evaluated_on": "held-out test split (never used for tuning, threshold or model selection)",
                "test_set": m["test_set"], "results_created_utc": m["created_utc"]}

    # ------------------------------------------------------------------------------------------
    def metrics(self) -> dict:
        """GET /api/metrics: test-set results for the five models at both thresholds, plus the reference rule."""
        return {
            **self._envelope(),
            "default_threshold": config.DEFAULT_THRESHOLD,
            "metric_names": list(METRIC_NAMES),
            "recommended_model": self.files["comparison_summary"]["recommended_model"],
            "models": [self._model_entry(k) for k in MODEL_KEYS],
            "clinical_reference_rule": self._reference_rule(),
            "disclaimer": config.DISCLAIMER,
        }

    def dashboard(self) -> dict:
        """GET /api/dashboard: all chart data as JSON. The front end draws the charts."""
        dist = self.files["class_distribution"]["pie_chart_class_distribution"]
        pies = {}
        for split in ("all", "train", "test"):
            counts = dist[split]
            total = counts["anemic"] + counts["not_anemic"]
            pies[split] = {
                "total": total,
                "slices": [
                    {"label": "Anemic (postpartum Hb < 10.0 g/dL)", "class": 1, "count": counts["anemic"],
                     "fraction": counts["anemic"] / total},
                    {"label": "Not anemic", "class": 0, "count": counts["not_anemic"],
                     "fraction": counts["not_anemic"] / total},
                ],
            }
        comparison = [self._model_entry(k) for k in MODEL_KEYS]
        cs = self.files["comparison_summary"]
        fna = self.files["false_negative_analysis"]["operating_threshold_fn_analysis"]
        roc = self.files["roc_curves"]["roc_curves"]
        cms = self.files["confusion_matrices"]["confusion_matrices"]
        return {
            **self._envelope(),
            "total_patients": pies["all"]["total"],
            "class_distribution": {
                "chart": "pie",
                "label_rule": dist.get("label_rule"),
                "all": pies["all"],
            },
            "train_test_distribution": {
                "chart": "pie_or_stacked_bar",
                "train": pies["train"],
                "test": pies["test"],
            },
            "model_comparison": {
                "chart": "grouped_bar",
                "metric_names": list(METRIC_NAMES),
                "models": comparison,
            },
            "confusion_matrices": {
                "chart": "matrix",
                "layout": "[[TN, FP], [FN, TP]] - rows actual (0, 1), columns predicted (0, 1)",
                "models": {k: cms[k] for k in (*MODEL_KEYS, REFERENCE_KEY) if k in cms},
            },
            "roc_curves": {
                "chart": "line",
                "x": "fpr",
                "y": "tpr",
                "models": {k: roc[k] for k in MODEL_KEYS if k in roc},
            },
            "false_negative_analysis": {
                "chart": "bar",
                "threshold": "operating",
                "models": {k: fna[k] for k in (*MODEL_KEYS, REFERENCE_KEY) if k in fna},
                "overlap": fna.get("overlap"),
                "false_negatives_operating": cs.get("false_negatives_operating"),
                "false_negatives_default": cs.get("false_negatives_default"),
            },
            "recommended_model": cs["recommended_model"],
            "best_on_test": {"note": cs.get("note"), "metrics": cs.get("best_on_test")},
            "clinical_reference_rule": {
                **self._reference_rule(),
                "false_negative_analysis": fna.get(REFERENCE_KEY),
            },
            "disclaimer": config.DISCLAIMER,
        }
