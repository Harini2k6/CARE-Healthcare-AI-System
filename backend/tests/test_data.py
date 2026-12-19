import unittest

import numpy as np
import pandas as pd

from care_ml import config, data, schema
from tests._shared import raw_dataset


class TestLoadingAndValidation(unittest.TestCase):
    def test_dimensions_and_column_names(self):
        df = raw_dataset()
        self.assertEqual(df.shape, (5000, 162))
        self.assertEqual(list(df.columns), list(schema.EXPECTED_COLUMNS))

    def test_validation_passes_on_approved_dataset(self):
        report = data.validate_dataset(raw_dataset())
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.checks["unique_patient_ids"], 5000)
        self.assertEqual(report.checks["duplicate_rows"], 0)
        self.assertEqual(report.checks["missing_in_required_inputs"],
                         {"AUDIT_result": 335, "cervical_cytology_status": 257})

    def test_data_types(self):
        df = raw_dataset()
        for col in schema.NUMERIC_FEATURES + schema.BINARY_FEATURES:
            if col in df.columns:
                self.assertTrue(pd.api.types.is_numeric_dtype(df[col]), col)
        for col in schema.CATEGORICAL_FEATURES:
            self.assertFalse(pd.api.types.is_numeric_dtype(df[col]), col)

    def test_validation_detects_problems(self):
        df = raw_dataset()
        self.assertFalse(data.validate_dataset(df.drop(columns=["bmi"])).ok)
        bad = df.copy(); bad["extra"] = 1
        self.assertFalse(data.validate_dataset(bad).ok)
        bad = df.copy(); bad.loc[0, "blood_group"] = "Z"
        self.assertFalse(data.validate_dataset(bad).ok)
        bad = df.copy(); bad.loc[0, "hemoglobin_third_trimester"] = np.nan
        self.assertFalse(data.validate_dataset(bad).ok)
        bad = df.copy(); bad.loc[0, "postpartum_anemia"] = 1 - bad.loc[0, "postpartum_anemia"]
        self.assertFalse(data.validate_dataset(bad).ok)
        bad = df.copy(); bad.loc[1, "patient_id"] = bad.loc[0, "patient_id"]
        self.assertFalse(data.validate_dataset(bad).ok)

    def test_loader_does_not_modify_source_file(self):
        before = data.file_sha256(config.DATASET_PATH)
        data.load_dataset()
        self.assertEqual(before, data.file_sha256(config.DATASET_PATH))


class TestTarget(unittest.TestCase):
    def test_target_counts_and_agreement(self):
        df = raw_dataset()
        y = data.build_target(df)
        self.assertEqual(int(y.sum()), 989)
        self.assertEqual(int((y == 0).sum()), 4011)
        self.assertAlmostEqual(float(y.mean()), 0.1978, places=4)
        self.assertTrue((y.to_numpy() == df["postpartum_anemia"].to_numpy()).all())

    def test_threshold_is_strict_less_than_10(self):
        df = pd.DataFrame({"postpartum_hemoglobin": [7.0, 9.9, 9.99, 10.0, 10.01, 14.0]})
        self.assertEqual(data.build_target(df).tolist(), [1, 1, 1, 0, 0, 0])

    def test_boundary_patients_at_exactly_10_are_negative(self):
        df = raw_dataset()
        y = data.build_target(df)
        at_ten = df["postpartum_hemoglobin"] == 10.0
        self.assertEqual(int(at_ten.sum()), 149)
        self.assertEqual(int(y[at_ten].sum()), 0)

    def test_missing_postpartum_hb_raises(self):
        with self.assertRaises(data.DatasetValidationError):
            data.build_target(pd.DataFrame({"postpartum_hemoglobin": [9.0, np.nan]}))


if __name__ == "__main__":
    unittest.main()
