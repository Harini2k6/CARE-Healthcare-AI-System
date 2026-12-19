"""The five approved CARE classifiers, their tuning grids, and model save/load helpers.

Exactly five algorithms: Dummy, Logistic Regression, Decision Tree, Random Forest, Bagging.
Every model is a Pipeline([("preprocess", <unfitted ColumnTransformer>), ("classifier", ...)]),
so imputation, scaling and encoding are refitted inside every cross-validation fold.

A saved model takes a DataFrame with the 77 MODEL_FEATURES (see features.build_feature_frame)
and returns probabilities; the operating threshold is stored in its metadata.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import BaggingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from . import config, schema
from .preprocessing import build_preprocessor_for

SEED = config.RANDOM_SEED


@dataclass(frozen=True)
class ModelSpec:
    key: str
    display_name: str
    make_classifier: Callable[[], object]
    param_grid: dict[str, list]   # keys prefixed with "classifier__"


MODEL_SPECS: dict[str, ModelSpec] = {
    "dummy": ModelSpec(
        "dummy", "Dummy Classifier",
        lambda: DummyClassifier(strategy="prior", random_state=SEED),
        # Fixed, deterministic baseline: always predicts the training prevalence. "stratified" (random guessing)
        # was dropped because ROC-AUC selection between two chance-level strategies only picks noise.
        {"classifier__strategy": ["prior"]},
    ),
    "logistic_regression": ModelSpec(
        "logistic_regression", "Logistic Regression",
        lambda: LogisticRegression(solver="liblinear", max_iter=5000, random_state=SEED),
        {"classifier__C": [0.001, 0.01, 0.1, 1.0, 10.0],
         "classifier__l1_ratio": [0.0, 1.0],            # 0 = L2 (ridge), 1 = L1 (lasso)
         "classifier__class_weight": [None, "balanced"]},
    ),
    "decision_tree": ModelSpec(
        "decision_tree", "Decision Tree",
        lambda: DecisionTreeClassifier(random_state=SEED),
        {"classifier__max_depth": [3, 4, 5, 6, 8],
         "classifier__min_samples_leaf": [5, 20, 50],
         "classifier__class_weight": [None, "balanced"]},
    ),
    "random_forest": ModelSpec(
        "random_forest", "Random Forest",
        lambda: RandomForestClassifier(n_estimators=200, max_features="sqrt", random_state=SEED, n_jobs=1),
        {"classifier__max_depth": [None, 10],
         "classifier__min_samples_leaf": [1, 5, 20],
         "classifier__class_weight": [None, "balanced_subsample"]},
    ),
    "bagging": ModelSpec(
        "bagging", "Bagging Classifier",
        lambda: BaggingClassifier(estimator=DecisionTreeClassifier(random_state=SEED),
                                  n_estimators=50, random_state=SEED, n_jobs=1),
        {"classifier__max_samples": [0.5, 1.0],
         "classifier__max_features": [0.5, 1.0],
         "classifier__estimator__max_depth": [None, 8]},
    ),
}

MODEL_KEYS: tuple[str, ...] = tuple(MODEL_SPECS)
assert len(MODEL_KEYS) == 5


def build_pipeline(key: str) -> Pipeline:
    """Unfitted preprocessing + classifier pipeline for one of the five approved algorithms."""
    spec = MODEL_SPECS[key]
    return Pipeline([("preprocess", build_preprocessor_for(key)), ("classifier", spec.make_classifier())])


def grid_size(key: str) -> int:
    return int(np.prod([len(v) for v in MODEL_SPECS[key].param_grid.values()]))


# --------------------------------------------------------------------------------------
# Data access
# --------------------------------------------------------------------------------------
def load_split(path: Path) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Return (X with the 77 features, y, patient_id) from a processed split CSV."""
    df = pd.read_csv(path, dtype={config.ID_COLUMN: str})
    X = df.loc[:, list(schema.MODEL_FEATURES)].copy()
    for col in schema.CATEGORICAL_FEATURES:
        X[col] = X[col].astype(object).where(X[col].notna(), np.nan)
    return X, df[config.TARGET_NAME].astype(int), df[config.ID_COLUMN]


# --------------------------------------------------------------------------------------
# Persistence (FastAPI-ready: joblib pipeline + JSON metadata)
# --------------------------------------------------------------------------------------
def model_path(key: str, models_dir: Path = config.MODELS_DIR) -> Path:
    return models_dir / f"{key}.joblib"


def metadata_path(key: str, models_dir: Path = config.MODELS_DIR) -> Path:
    return models_dir / f"{key}_metadata.json"


def save_model(key: str, pipeline: Pipeline, metadata: dict, models_dir: Path = config.MODELS_DIR) -> None:
    models_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, model_path(key, models_dir), compress=3)
    metadata_path(key, models_dir).write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def load_model(key: str, models_dir: Path = config.MODELS_DIR) -> tuple[Pipeline, dict]:
    """Load a trained pipeline and its metadata. Only load artefacts produced by CARE itself."""
    pipeline = joblib.load(model_path(key, models_dir))
    metadata = json.loads(metadata_path(key, models_dir).read_text(encoding="utf-8"))
    return pipeline, metadata


def predict_risk(pipeline: Pipeline, threshold: float, X: pd.DataFrame) -> pd.DataFrame:
    """Probability of postpartum anemia and the binary decision at the stored operating threshold."""
    missing = [c for c in schema.MODEL_FEATURES if c not in X.columns]
    if missing:
        raise KeyError(f"missing model features: {missing}")
    proba = pipeline.predict_proba(X.loc[:, list(schema.MODEL_FEATURES)])[:, 1]
    return pd.DataFrame({"probability": proba, "predicted_anemia": (proba >= threshold).astype(int)},
                        index=X.index)
