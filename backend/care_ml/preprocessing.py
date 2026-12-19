"""Reusable sklearn preprocessing for the 77 model features.

The preprocessor is always a *new, unfitted* object; it is meant to sit as the first step of a
Pipeline([("preprocess", ...), ("classifier", ...)]) so that cross_validate / GridSearchCV fit it on
the training folds only. Nothing in this module looks at test data or at the target.

    numeric (36)     : median imputation -> StandardScaler (scaling only when scale_numeric=True)
    binary  (37)     : most-frequent imputation, left as 0/1
    categorical (4)  : constant "missing" imputation -> one-hot with fixed category levels (16 columns)
    output width     : 36 + 37 + 16 = 89 columns
"""

from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config, schema
from .features import FeatureBuilder

# Algorithms that need scaled numeric inputs. Trees, ensembles of trees and the Dummy baseline do not.
SCALE_NUMERIC_FOR = {"logistic_regression": True, "dummy": False, "decision_tree": False,
                     "random_forest": False, "bagging": False}


def build_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    numeric_steps = [("impute", SimpleImputer(strategy="median"))]
    if scale_numeric:
        numeric_steps.append(("scale", StandardScaler()))
    categorical_levels = [list(schema.CATEGORY_LEVELS[c]) + [schema.MISSING_CATEGORY]
                          for c in schema.CATEGORICAL_FEATURES]
    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric", Pipeline(numeric_steps), list(schema.NUMERIC_FEATURES)),
            ("binary", SimpleImputer(strategy="most_frequent"), list(schema.BINARY_FEATURES)),
            ("categorical", Pipeline([
                ("impute", SimpleImputer(strategy="constant", fill_value=schema.MISSING_CATEGORY)),
                ("onehot", OneHotEncoder(categories=categorical_levels, handle_unknown="ignore",
                                         sparse_output=False)),
            ]), list(schema.CATEGORICAL_FEATURES)),
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )
    return preprocessor.set_output(transform="pandas")


def build_preprocessor_for(algorithm: str) -> ColumnTransformer:
    return build_preprocessor(scale_numeric=SCALE_NUMERIC_FOR[algorithm])


def build_inference_pipeline(scale_numeric: bool = True) -> Pipeline:
    """Raw patient record(s) -> 77 features -> preprocessed matrix. A classifier is appended in Phase 4."""
    return Pipeline([
        ("features", FeatureBuilder()),
        ("preprocess", build_preprocessor(scale_numeric)),
    ])


def make_cv(random_state: int = config.RANDOM_SEED) -> RepeatedStratifiedKFold:
    """Approved cross-validation: repeated stratified K-fold on the training split only."""
    return RepeatedStratifiedKFold(n_splits=config.CV_N_SPLITS, n_repeats=config.CV_N_REPEATS,
                                   random_state=random_state)


def n_output_columns() -> int:
    """Width of the preprocessed matrix: numeric + binary + one-hot levels (incl. 'missing')."""
    return (len(schema.NUMERIC_FEATURES) + len(schema.BINARY_FEATURES)
            + sum(len(schema.CATEGORY_LEVELS[c]) + 1 for c in schema.CATEGORICAL_FEATURES))
