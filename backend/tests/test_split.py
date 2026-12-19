import unittest

import pandas as pd

from care_ml import config, data
from care_ml.splitting import stratified_split
from tests._shared import pipeline_run, raw_dataset, read_output


class TestSplit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assign = read_output("split_assignments.csv")
        cls.train = read_output("train.csv")
        cls.test = read_output("test.csv")

    def test_sizes_are_75_25(self):
        self.assertEqual(len(self.train), 3750)
        self.assertEqual(len(self.test), 1250)
        self.assertEqual(self.assign["split"].value_counts().to_dict(), {"train": 3750, "test": 1250})

    def test_train_and_test_are_disjoint_and_complete(self):
        train_ids, test_ids = set(self.train[config.ID_COLUMN]), set(self.test[config.ID_COLUMN])
        self.assertTrue(train_ids.isdisjoint(test_ids))
        self.assertEqual(len(train_ids | test_ids), 5000)
        self.assertEqual(train_ids | test_ids, set(raw_dataset()[config.ID_COLUMN]))
        self.assertEqual(train_ids, set(self.assign.loc[self.assign.split == "train", config.ID_COLUMN]))

    def test_class_proportions_preserved(self):
        overall = 989 / 5000
        self.assertEqual(int(self.train[config.TARGET_NAME].sum()), 742)
        self.assertEqual(int(self.test[config.TARGET_NAME].sum()), 247)
        self.assertAlmostEqual(self.train[config.TARGET_NAME].mean(), overall, delta=0.001)
        self.assertAlmostEqual(self.test[config.TARGET_NAME].mean(), overall, delta=0.001)

    def test_saved_targets_match_target_rule(self):
        df = raw_dataset()
        y = data.build_target(df).set_axis(df[config.ID_COLUMN])
        for part in (self.train, self.test):
            self.assertTrue((part[config.TARGET_NAME].to_numpy()
                             == y.loc[part[config.ID_COLUMN]].to_numpy()).all())

    def test_split_is_reproducible(self):
        df = raw_dataset()
        again = stratified_split(df[config.ID_COLUMN].astype(str), data.build_target(df))
        pd.testing.assert_frame_equal(again.reset_index(drop=True), self.assign, check_dtype=False)

    def test_different_seed_gives_different_split(self):
        df = raw_dataset()
        other = stratified_split(df[config.ID_COLUMN].astype(str), data.build_target(df), random_state=7)
        self.assertFalse((other["split"].to_numpy() == self.assign["split"].to_numpy()).all())

    def test_saved_features_match_rebuilt_features_row_by_row(self):
        from care_ml.features import build_feature_frame
        df = raw_dataset()
        X = build_feature_frame(df).set_axis(df[config.ID_COLUMN].astype(str))
        sample = self.test.head(200).set_index(config.ID_COLUMN)
        expected = X.loc[sample.index]
        for col in ("hemoglobin_third_trimester", "hb_trend_t2_minus_t0", "weight_gain_to_visit6",
                    "preeclampsia_pre_delivery", "bmi"):
            pd.testing.assert_series_equal(sample[col], expected[col], check_names=False, atol=1e-9)

    def test_source_dataset_unchanged_by_pipeline(self):
        _, metadata, sha_before = pipeline_run()
        self.assertEqual(metadata["source"]["sha256_before"], sha_before)
        self.assertEqual(data.file_sha256(config.DATASET_PATH), sha_before)
        self.assertEqual(metadata["n_model_features"], 77)
        self.assertEqual(metadata["preprocessing_dry_run"]["cv"]["folds_without_missing_after_preprocessing"], 25)


if __name__ == "__main__":
    unittest.main()
