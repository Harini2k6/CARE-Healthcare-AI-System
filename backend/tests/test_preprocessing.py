import unittest

import numpy as np
import pandas as pd
from sklearn.base import clone

from care_ml import config, schema
from care_ml.preprocessing import (build_inference_pipeline, build_preprocessor, build_preprocessor_for,
                                   make_cv, n_output_columns)
from tests._shared import raw_dataset, read_output


def _train_test():
    train, test = read_output("train.csv"), read_output("test.csv")
    cols = list(schema.MODEL_FEATURES)
    for df in (train, test):
        for c in schema.CATEGORICAL_FEATURES:
            df[c] = df[c].astype(object).where(df[c].notna(), np.nan)
    return train[cols], train[config.TARGET_NAME], test[cols], test[config.TARGET_NAME]


class TestPreprocessor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.X_train, cls.y_train, cls.X_test, cls.y_test = _train_test()

    def test_no_missing_values_after_preprocessing(self):
        for scaled in (True, False):
            pre = build_preprocessor(scale_numeric=scaled)
            Z_train, Z_test = pre.fit_transform(self.X_train), pre.transform(self.X_test)
            self.assertEqual(Z_train.shape, (3750, n_output_columns()))
            self.assertEqual(Z_test.shape, (1250, n_output_columns()))
            self.assertEqual(int(Z_train.isna().sum().sum()), 0)
            self.assertEqual(int(Z_test.isna().sum().sum()), 0)
            self.assertTrue(np.isfinite(Z_test.to_numpy(float)).all())

    def test_output_width_is_89(self):
        self.assertEqual(n_output_columns(), 89)

    def test_fully_missing_record_is_imputed(self):
        pre = build_preprocessor().fit(self.X_train)
        empty = pd.DataFrame([{c: np.nan for c in schema.MODEL_FEATURES}])
        Z = pre.transform(empty)
        self.assertEqual(int(Z.isna().sum().sum()), 0)
        self.assertEqual(Z["categorical__cervical_cytology_status_missing"].iloc[0], 1.0)

    def test_unseen_category_is_ignored_not_an_error(self):
        pre = build_preprocessor().fit(self.X_train)
        row = self.X_test.head(1).copy()
        row["blood_group"] = "unknown"
        Z = pre.transform(row)
        onehot = [c for c in Z.columns if c.startswith("categorical__blood_group_")]
        self.assertEqual(float(Z[onehot].sum(axis=1).iloc[0]), 0.0)

    def test_statistics_come_from_training_data_only(self):
        pre = build_preprocessor().fit(self.X_train)
        num_imputer = pre.named_transformers_["numeric"].named_steps["impute"]
        scaler = pre.named_transformers_["numeric"].named_steps["scale"]
        train_num = self.X_train[list(schema.NUMERIC_FEATURES)]
        all_num = pd.concat([self.X_train, self.X_test])[list(schema.NUMERIC_FEATURES)]
        np.testing.assert_allclose(num_imputer.statistics_, train_num.median().to_numpy())
        np.testing.assert_allclose(scaler.mean_, train_num.mean().to_numpy())
        self.assertFalse(np.allclose(scaler.mean_, all_num.mean().to_numpy()))
        bin_imputer = pre.named_transformers_["binary"]
        self.assertEqual(bin_imputer.statistics_[list(schema.BINARY_FEATURES).index("AUDIT_result")],
                         self.X_train["AUDIT_result"].mode()[0])

    def test_preprocessor_refit_inside_each_cv_fold(self):
        cv = make_cv()
        folds = list(cv.split(self.X_train, self.y_train))
        self.assertEqual(len(folds), config.CV_N_SPLITS * config.CV_N_REPEATS)
        template = build_preprocessor()
        for train_idx, val_idx in folds[:5]:
            self.assertTrue(set(train_idx).isdisjoint(val_idx))
            pre = clone(template).fit(self.X_train.iloc[train_idx])
            scaler = pre.named_transformers_["numeric"].named_steps["scale"]
            fold_mean = self.X_train.iloc[train_idx][list(schema.NUMERIC_FEATURES)].mean().to_numpy()
            np.testing.assert_allclose(scaler.mean_, fold_mean)
            Z_val = pre.transform(self.X_train.iloc[val_idx])
            self.assertEqual(int(Z_val.isna().sum().sum()), 0)
            fold_prev = self.y_train.iloc[val_idx].mean()
            self.assertAlmostEqual(fold_prev, self.y_train.mean(), delta=0.01)

    def test_binary_features_are_not_scaled(self):
        Z = build_preprocessor(scale_numeric=True).fit_transform(self.X_train)
        binary_cols = [f"binary__{c}" for c in schema.BINARY_FEATURES]
        self.assertTrue(Z[binary_cols].isin([0.0, 1.0]).all().all())

    def test_scaling_only_for_logistic_regression(self):
        self.assertIn("scale", build_preprocessor_for("logistic_regression")
                      .transformers[0][1].named_steps)
        for algo in ("dummy", "decision_tree", "random_forest", "bagging"):
            self.assertNotIn("scale", build_preprocessor_for(algo).transformers[0][1].named_steps)

    def test_inference_pipeline_from_raw_records(self):
        raw = raw_dataset()
        pipe = build_inference_pipeline().fit(raw.head(3750))
        Z = pipe.transform(raw.tail(10))
        self.assertEqual(Z.shape, (10, n_output_columns()))
        self.assertEqual(int(Z.isna().sum().sum()), 0)


if __name__ == "__main__":
    unittest.main()
