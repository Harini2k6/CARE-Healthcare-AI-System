import unittest

from care_ml import schema
from tests._shared import raw_dataset


class TestSchema(unittest.TestCase):
    def test_schema_integrity(self):
        schema.check_schema_integrity()

    def test_exactly_77_model_features(self):
        self.assertEqual(len(schema.MODEL_FEATURES), 77)
        self.assertEqual(len(set(schema.MODEL_FEATURES)), 77)
        self.assertEqual(len(schema.RAW_FEATURES), 71)
        self.assertEqual(len(schema.ENGINEERED_FEATURES), 6)

    def test_engineered_feature_names_match_approved_list(self):
        self.assertEqual(schema.ENGINEERED_FEATURES, (
            "hb_trend_t2_minus_t0", "hb_min_antenatal", "weight_gain_to_visit6",
            "preeclampsia_pre_delivery", "gestational_hypertension_pre_delivery",
            "fetal_growth_restriction_pre_delivery"))

    def test_raw_feature_group_sizes_match_section_12_2(self):
        groups = {}
        for spec in schema.RAW_FEATURE_SPECS:
            groups[spec.group] = groups.get(spec.group, 0) + 1
        self.assertEqual(groups, {"Hemoglobin": 3, "Pre-pregnancy": 12, "First trimester": 25,
                                  "Second trimester": 12, "Third trimester": 19})

    def test_every_dataset_column_classified_exactly_once(self):
        cols = set(raw_dataset().columns)
        self.assertEqual(cols, set(schema.EXPECTED_COLUMNS))
        self.assertEqual(set(schema.RAW_FEATURES) | set(schema.EXCLUDED_COLUMNS), cols)
        self.assertTrue(set(schema.RAW_FEATURES).isdisjoint(schema.EXCLUDED_COLUMNS))
        self.assertEqual(len(schema.EXCLUDED_COLUMNS), 91)

    def test_exclusion_group_sizes(self):
        sizes = {k: len(v) for k, v in schema.EXCLUDED.items()}
        self.assertEqual(sizes["target"], 2)
        self.assertEqual(sizes["postpartum (Consultation 8)"], 19)
        self.assertEqual(sizes["follow-up (4 and 6 months)"], 8)
        self.assertEqual(sizes["delivery"], 7)
        self.assertEqual(sizes["consultation 7 (sensitivity analysis only)"], 7)
        self.assertEqual(sizes["constant"], 8)
        self.assertEqual(sizes["duplicate"], 2)
        self.assertEqual(sizes["raw date"], 12)
        self.assertEqual(sizes["identifier"], 1)

    def test_required_inputs_contain_no_leakage_columns(self):
        self.assertTrue(set(schema.REQUIRED_INPUT_COLUMNS).isdisjoint(schema.LEAKAGE_COLUMNS))
        for name in schema.REQUIRED_INPUT_COLUMNS:
            self.assertNotIn("postpartum", name)
            self.assertNotIn("delivery", name)
            self.assertNotIn("_date", name)

    def test_named_leakage_columns_are_excluded(self):
        for col in ("postpartum_hemoglobin", "postpartum_anemia", "postpartum_blood_pressure_systolic",
                    "postpartum_blood_pressure_diastolic", "postpartum_temperature", "visit8_weight_kg",
                    "postpartum_weight_loss", "EPDS_score", "delivery_type", "Bishop_score",
                    "total_weight_gain", "labor_induction", "patient_id", "visit7_date"):
            self.assertIn(col, schema.EXCLUDED_COLUMNS, col)
            self.assertNotIn(col, schema.MODEL_FEATURES, col)


if __name__ == "__main__":
    unittest.main()
