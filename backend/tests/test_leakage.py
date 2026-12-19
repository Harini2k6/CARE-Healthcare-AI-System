import unittest

import numpy as np
import pandas as pd

from care_ml import config, data, schema
from care_ml.features import build_feature_frame
from care_ml.prepare import check_no_leakage
from tests._shared import raw_dataset, read_output


class TestNoProhibitedColumns(unittest.TestCase):
    def test_feature_frame_has_no_excluded_columns(self):
        X = build_feature_frame(raw_dataset())
        self.assertTrue(set(X.columns).isdisjoint(schema.EXCLUDED_COLUMNS))
        self.assertNotIn(config.TARGET_NAME, X.columns)
        check_no_leakage(X)

    def test_leakage_check_rejects_prohibited_column(self):
        X = build_feature_frame(raw_dataset())
        for col in ("postpartum_hemoglobin", "delivery_type", "Bishop_score", "patient_id"):
            bad = X.copy()
            bad[col] = 0
            with self.assertRaises(AssertionError, msg=col):
                check_no_leakage(bad)

    def test_saved_files_contain_only_id_features_and_target(self):
        expected = [config.ID_COLUMN, *schema.MODEL_FEATURES, config.TARGET_NAME]
        for name in ("train.csv", "test.csv"):
            self.assertEqual(list(read_output(name).columns), expected, name)


class TestNoTargetLeakage(unittest.TestCase):
    def test_features_do_not_change_when_post_cutoff_data_changes(self):
        df = raw_dataset()
        before = build_feature_frame(df)
        tampered = df.copy()
        rng = np.random.default_rng(0)
        for col in schema.EXCLUDED_COLUMNS:
            if col in schema.ENGINEERING_SOURCE_ONLY:
                continue
            tampered[col] = rng.permutation(tampered[col].to_numpy())
        pd.testing.assert_frame_equal(before, build_feature_frame(tampered))

    def test_no_feature_reproduces_the_target(self):
        df = raw_dataset()
        X = build_feature_frame(df)
        y = data.build_target(df)
        numeric = X.select_dtypes("number")
        for col in numeric.columns:
            s = numeric[col]
            if s.nunique() < 2:
                continue
            r = abs(np.corrcoef(s.fillna(s.median()), y)[0, 1])
            self.assertLess(r, 0.9, f"{col} correlates {r:.3f} with the target")
            self.assertFalse((s == y).all(), col)

    def test_postpartum_hb_never_reaches_features(self):
        df = raw_dataset()
        shifted = df.copy()
        shifted["postpartum_hemoglobin"] = shifted["postpartum_hemoglobin"] + 5
        pd.testing.assert_frame_equal(build_feature_frame(df), build_feature_frame(shifted))


if __name__ == "__main__":
    unittest.main()
