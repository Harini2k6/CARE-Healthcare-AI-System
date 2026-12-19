"""Engineered features (section 12.3) and construction of the 77-column model feature frame.

All calculations are row-wise and use only pre-delivery columns, so they hold no fitted state and
cannot leak information between training and test rows. Missing inputs give a missing output
(NaN), which the preprocessing pipeline then imputes inside each cross-validation fold.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from . import config, schema


def _flag(condition: pd.Series, *inputs: pd.Series) -> pd.Series:
    """1.0/0.0 where every input is present, NaN otherwise."""
    present = pd.concat(inputs, axis=1).notna().all(axis=1)
    return pd.Series(np.where(present, condition.astype(float), np.nan), index=condition.index)


def _bp_elevated(systolic: pd.Series, diastolic: pd.Series) -> pd.Series:
    return (systolic >= config.BP_SYSTOLIC_ELEVATED) | (diastolic >= config.BP_DIASTOLIC_ELEVATED)


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return the six engineered features for each row of df (same index)."""
    num = lambda c: pd.to_numeric(df[c], errors="coerce")  # noqa: E731
    hb0 = num("hemoglobin_first_trimester")
    hb1 = num("hemoglobin_second_trimester")
    hb2 = num("hemoglobin_third_trimester")
    w1, w6 = num("visit1_weight_kg"), num("visit6_weight_kg")
    sbp29, dbp29 = num("blood_pressure_week29_systolic"), num("blood_pressure_week29_diastolic")
    sbp_r = num("repeated_third_trimester_blood_pressure_systolic")
    dbp_r = num("repeated_third_trimester_blood_pressure_diastolic")
    proteinuria = num("third_trimester_24h_proteinuria_mg")
    efw_pct = num("estimated_fetal_weight_third_trimester_percentile")

    # A BP pair counts as elevated only if at least one of its two values is present.
    both_elevated = _bp_elevated(sbp29, dbp29) & _bp_elevated(sbp_r, dbp_r)
    bp_inputs = (sbp29.combine(dbp29, lambda a, b: a if pd.notna(a) else b),
                 sbp_r.combine(dbp_r, lambda a, b: a if pd.notna(a) else b))

    out = pd.DataFrame(index=df.index)
    out["hb_trend_t2_minus_t0"] = (hb2 - hb0).round(6)
    out["hb_min_antenatal"] = pd.concat([hb0, hb1, hb2], axis=1).min(axis=1, skipna=False)
    out["weight_gain_to_visit6"] = (w6 - w1).round(6)
    out["preeclampsia_pre_delivery"] = _flag(
        both_elevated & (proteinuria >= config.PROTEINURIA_PREECLAMPSIA_MG), *bp_inputs, proteinuria)
    out["gestational_hypertension_pre_delivery"] = _flag(
        both_elevated & (proteinuria < config.PROTEINURIA_PREECLAMPSIA_MG), *bp_inputs, proteinuria)
    out["fetal_growth_restriction_pre_delivery"] = _flag(efw_pct < config.FGR_PERCENTILE_CUTOFF, efw_pct)
    return out[list(schema.ENGINEERED_FEATURES)]


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return exactly the 77 approved model features, in schema order.

    Only REQUIRED_INPUT_COLUMNS are read: the 71 raw features plus the two weights used for
    weight_gain_to_visit6. Any other column in df (target, postpartum, delivery, dates ...) is ignored.
    """
    missing = [c for c in schema.REQUIRED_INPUT_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(f"input is missing required columns: {missing}")
    inputs = df.loc[:, list(schema.REQUIRED_INPUT_COLUMNS)]
    raw = inputs.loc[:, list(schema.RAW_FEATURES)].copy()
    for col in schema.CATEGORICAL_FEATURES:
        raw[col] = raw[col].astype(object).where(raw[col].notna(), np.nan)
    for col in schema.NUMERIC_FEATURES + schema.BINARY_FEATURES:
        if col in raw.columns:
            raw[col] = pd.to_numeric(raw[col], errors="coerce").astype(float)
    features = pd.concat([raw, engineer_features(inputs)], axis=1)
    return features.loc[:, list(schema.MODEL_FEATURES)]


class FeatureBuilder(BaseEstimator, TransformerMixin):
    """Stateless sklearn transformer: raw record(s) -> 77-feature frame (for backend inference)."""

    def fit(self, X, y=None):  # noqa: N803 - sklearn naming
        return self

    def transform(self, X):  # noqa: N803
        return build_feature_frame(pd.DataFrame(X))

    def get_feature_names_out(self, input_features=None):
        return np.asarray(schema.MODEL_FEATURES, dtype=object)
