"""Loads the five saved Phase 4 pipelines once, at startup, and serves predictions.

Models are only ever loaded (joblib) and called with predict_proba. Nothing here fits, refits or
writes a model. The operating threshold comes from each model's saved metadata, and at load time
it is checked against model_index.json.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from care_ml import config, schema
from care_ml.features import FeatureBuilder
from care_ml.model_registry import MODEL_KEYS, load_model, predict_risk

PREDICTION_TIME_POINT = "Scenario B: after Consultation 6 (34-36 weeks), before delivery"
TARGET_DEFINITION = f"Postpartum anemia = postpartum hemoglobin < {config.HB_THRESHOLD_G_DL} g/dL"

# Metadata fields that are never sent to API clients (hashes of patient identifiers, file names).
_PRIVATE_KEYS = frozenset({"train_patient_ids_sha256", "patient_ids_sha256", "file", "metadata", "usage"})


class ModelLoadError(RuntimeError):
    """Raised at startup if the saved artefacts are missing or inconsistent."""


@dataclass(frozen=True)
class LoadedModel:
    key: str
    display_name: str
    pipeline: Pipeline
    metadata: dict
    threshold: float


def public_view(obj):
    """Recursively drop private keys from a metadata structure."""
    if isinstance(obj, dict):
        return {k: public_view(v) for k, v in obj.items() if k not in _PRIVATE_KEYS}
    if isinstance(obj, list):
        return [public_view(v) for v in obj]
    return obj


class ModelStore:
    """All five trained pipelines plus their metadata, held in memory for the app's lifetime."""

    def __init__(self, models_dir: Path, allow_fast_models: bool = False):
        self._feature_builder = FeatureBuilder()
        index_path = models_dir / "model_index.json"
        if not index_path.is_file():
            raise ModelLoadError("model_index.json not found - run `python -m care_ml.train` first")
        self.index = json.loads(index_path.read_text(encoding="utf-8"))
        if set(self.index.get("models", {})) != set(MODEL_KEYS):
            raise ModelLoadError("model_index.json does not list exactly the five approved models")
        self.recommended_key: str = self.index["recommended_model"]["model_key"]

        self.models: dict[str, LoadedModel] = {}
        for key in MODEL_KEYS:
            try:
                pipeline, meta = load_model(key, models_dir)
            except FileNotFoundError as exc:
                raise ModelLoadError(f"saved model '{key}' is missing") from exc
            threshold = float(meta["operating_threshold"]["threshold"])
            if not math.isclose(threshold, float(self.index["models"][key]["operating_threshold"]), abs_tol=1e-12):
                raise ModelLoadError(f"threshold mismatch between metadata and model_index for '{key}'")
            if tuple(meta["input_features"]) != schema.MODEL_FEATURES:
                raise ModelLoadError(f"'{key}' was trained on a different feature list")
            if meta.get("fast_mode") and not allow_fast_models:
                raise ModelLoadError(f"'{key}' is a fast-mode (smoke test) model, not a production model")
            self.models[key] = LoadedModel(key, meta["model"], pipeline, meta, threshold)

    # ------------------------------------------------------------------------------------------
    def predict(self, key: str, patient: dict) -> dict:
        """Score one validated patient record (the 73 API inputs) with the chosen model."""
        model = self.models[key]
        record = {name: (np.nan if patient.get(name) is None else patient[name])
                  for name in schema.REQUIRED_INPUT_COLUMNS}
        raw = pd.DataFrame([record], columns=list(schema.REQUIRED_INPUT_COLUMNS))
        features = self._feature_builder.transform(raw)          # 77 columns, in schema order
        risk = predict_risk(model.pipeline, model.threshold, features)
        probability = float(risk["probability"].iloc[0])
        predicted = int(risk["predicted_anemia"].iloc[0])

        imputed = [name for name in schema.REQUIRED_INPUT_COLUMNS if patient.get(name) is None]
        warnings: list[str] = []
        if key == "dummy":
            warnings.append("Dummy Classifier is a chance-level baseline (it always returns the training "
                            "prevalence); do not use it for decisions.")
        if imputed:
            warnings.append(f"{len(imputed)} input(s) were not recorded and were imputed from training data.")
        return {
            "model_key": key,
            "model": model.display_name,
            "is_recommended_model": key == self.recommended_key,
            "predicted_class": predicted,
            "predicted_label": ("Elevated risk of postpartum anemia" if predicted
                                else "Not predicted to develop postpartum anemia"),
            "anemia_probability": probability,
            "operating_threshold": model.threshold,
            "threshold_source": model.metadata.get("threshold_source", ""),
            "imputed_inputs": imputed,
            "prediction_timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "prediction_time_point": PREDICTION_TIME_POINT,
            "target_definition": TARGET_DEFINITION,
            "warnings": warnings,
            "disclaimer": config.DISCLAIMER,
        }

    # ------------------------------------------------------------------------------------------
    def model_info(self) -> dict:
        """Read-only summary of the five models for GET /api/models (taken from saved metadata)."""
        models = []
        for key in MODEL_KEYS:
            m = self.models[key]
            meta = m.metadata
            op = meta["operating_threshold"]
            models.append({
                "model_key": key,
                "model": m.display_name,
                "is_recommended": key == self.recommended_key,
                "algorithm": type(m.pipeline.named_steps["classifier"]).__name__,
                "best_hyperparameters": meta["best_params"],
                "hyperparameter_grid": meta.get("param_grid", {}),
                "n_candidates": meta.get("n_candidates"),
                "cross_validation": public_view(meta["cv"]),
                "operating_threshold": m.threshold,
                "threshold_rule": op.get("rule"),
                "threshold_target_recall": op.get("target_recall"),
                "threshold_target_met": op.get("target_met"),
                "threshold_source": meta.get("threshold_source"),
                "out_of_fold_metrics_at_operating_threshold": op.get("oof_metrics"),
                "train_rows": meta.get("train_rows"),
                "train_positives": meta.get("train_positives"),
                "trained_utc": meta.get("created_utc"),
                "sklearn_version": meta.get("sklearn_version"),
            })
        return {
            "n_models": len(models),
            "recommended_model": public_view(self.index["recommended_model"]),
            "default_model": self.recommended_key,
            "prediction_time_point": PREDICTION_TIME_POINT,
            "target_definition": TARGET_DEFINITION,
            "n_model_features": len(schema.MODEL_FEATURES),
            "n_api_inputs": len(schema.REQUIRED_INPUT_COLUMNS),
            "models": models,
            "disclaimer": config.DISCLAIMER,
        }
