import unittest

import numpy as np
import pandas as pd

from care_ml import schema
from care_ml.features import FeatureBuilder, build_feature_frame, engineer_features
from tests._shared import raw_dataset


def _row(**overrides):
    base = {
        "hemoglobin_first_trimester": 12.0, "hemoglobin_second_trimester": 11.0,
        "hemoglobin_third_trimester": 11.5, "visit1_weight_kg": 60.0, "visit6_weight_kg": 70.5,
        "blood_pressure_week29_systolic": 120.0, "blood_pressure_week29_diastolic": 75.0,
        "repeated_third_trimester_blood_pressure_systolic": 118.0,
        "repeated_third_trimester_blood_pressure_diastolic": 74.0,
        "third_trimester_24h_proteinuria_mg": 100.0,
        "estimated_fetal_weight_third_trimester_percentile": 50.0,
    }
    base.update(overrides)
    return base


def _eng(*rows):
    return engineer_features(pd.DataFrame(list(rows)))


class TestEngineeredFeatureCalculations(unittest.TestCase):
    def test_hemoglobin_and_weight_features(self):
        e = _eng(_row()).iloc[0]
        self.assertAlmostEqual(e["hb_trend_t2_minus_t0"], -0.5)
        self.assertAlmostEqual(e["hb_min_antenatal"], 11.0)
        self.assertAlmostEqual(e["weight_gain_to_visit6"], 10.5)

    def test_hypertensive_flags_boundaries(self):
        rows = [
            _row(),  # normotensive
            _row(blood_pressure_week29_systolic=140, repeated_third_trimester_blood_pressure_systolic=140,
                 third_trimester_24h_proteinuria_mg=299.9),  # both SBP exactly 140 -> GH
            _row(blood_pressure_week29_diastolic=90, repeated_third_trimester_blood_pressure_diastolic=90,
                 third_trimester_24h_proteinuria_mg=300),  # both DBP exactly 90, proteinuria 300 -> PE
            _row(blood_pressure_week29_systolic=150, third_trimester_24h_proteinuria_mg=500),  # only one elevated
            _row(blood_pressure_week29_systolic=139.9, repeated_third_trimester_blood_pressure_systolic=160,
                 third_trimester_24h_proteinuria_mg=400),  # 139.9 is not elevated
        ]
        e = _eng(*rows)
        self.assertEqual(e["preeclampsia_pre_delivery"].tolist(), [0, 0, 1, 0, 0])
        self.assertEqual(e["gestational_hypertension_pre_delivery"].tolist(), [0, 1, 0, 0, 0])
        both = e["preeclampsia_pre_delivery"] + e["gestational_hypertension_pre_delivery"]
        self.assertTrue((both <= 1).all())

    def test_fgr_flag_boundary(self):
        e = _eng(_row(estimated_fetal_weight_third_trimester_percentile=9),
                 _row(estimated_fetal_weight_third_trimester_percentile=10),
                 _row(estimated_fetal_weight_third_trimester_percentile=2))
        self.assertEqual(e["fetal_growth_restriction_pre_delivery"].tolist(), [1, 0, 1])

    def test_missing_inputs_give_missing_outputs(self):
        e = _eng(_row(hemoglobin_second_trimester=np.nan, visit6_weight_kg=np.nan,
                      third_trimester_24h_proteinuria_mg=np.nan,
                      estimated_fetal_weight_third_trimester_percentile=np.nan)).iloc[0]
        self.assertTrue(np.isnan(e["hb_min_antenatal"]))
        self.assertTrue(np.isnan(e["weight_gain_to_visit6"]))
        self.assertTrue(np.isnan(e["preeclampsia_pre_delivery"]))
        self.assertTrue(np.isnan(e["gestational_hypertension_pre_delivery"]))
        self.assertTrue(np.isnan(e["fetal_growth_restriction_pre_delivery"]))
        self.assertAlmostEqual(e["hb_trend_t2_minus_t0"], -0.5)

    def test_matches_dataset_on_all_5000_patients(self):
        df = raw_dataset()
        e = engineer_features(df)
        np.testing.assert_allclose(e["hb_trend_t2_minus_t0"],
                                   df["hemoglobin_third_trimester"] - df["hemoglobin_first_trimester"], atol=1e-9)
        np.testing.assert_allclose(e["hb_min_antenatal"],
                                   df[["hemoglobin_first_trimester", "hemoglobin_second_trimester",
                                       "hemoglobin_third_trimester"]].min(axis=1))
        np.testing.assert_allclose(e["weight_gain_to_visit6"],
                                   df["visit6_weight_kg"] - df["visit1_weight_kg"], atol=1e-9)
        # Recalculated flags reproduce the dataset's own diagnosis columns exactly.
        self.assertTrue((e["preeclampsia_pre_delivery"] == df["preeclampsia"]).all())
        self.assertTrue((e["gestational_hypertension_pre_delivery"] == df["gestational_hypertension"]).all())
        self.assertTrue((e["fetal_growth_restriction_pre_delivery"] == df["fetal_growth_restriction"]).all())
        self.assertEqual(int(e["preeclampsia_pre_delivery"].sum()), 144)
        self.assertFalse(e.isna().any().any())


class TestFeatureFrame(unittest.TestCase):
    def test_exactly_77_features_in_schema_order(self):
        X = build_feature_frame(raw_dataset())
        self.assertEqual(X.shape, (5000, 77))
        self.assertEqual(list(X.columns), list(schema.MODEL_FEATURES))

    def test_raw_features_are_copied_unchanged(self):
        df = raw_dataset()
        X = build_feature_frame(df)
        for col in schema.RAW_FEATURES:
            pd.testing.assert_series_equal(X[col].astype(object), df[col].astype(object).where(df[col].notna(), np.nan),
                                           check_names=False, check_dtype=False)

    def test_only_expected_missing_values(self):
        X = build_feature_frame(raw_dataset())
        missing = {c: int(n) for c, n in X.isna().sum().items() if n}
        self.assertEqual(missing, {"AUDIT_result": 335, "cervical_cytology_status": 257})

    def test_works_from_required_inputs_only(self):
        df = raw_dataset()
        full = build_feature_frame(df)
        minimal = build_feature_frame(df[list(schema.REQUIRED_INPUT_COLUMNS)])
        pd.testing.assert_frame_equal(full, minimal)

    def test_missing_required_column_raises(self):
        with self.assertRaises(KeyError):
            build_feature_frame(raw_dataset().drop(columns=["hemoglobin_third_trimester"]))

    def test_transformer_matches_function(self):
        df = raw_dataset().head(50)
        pd.testing.assert_frame_equal(FeatureBuilder().fit_transform(df), build_feature_frame(df))
        self.assertEqual(len(FeatureBuilder().get_feature_names_out()), 77)


if __name__ == "__main__":
    unittest.main()
