"""Uploaded-dataset validation, isolated labelled runs, ranking and unlabelled prediction.

All runs use small synthetic datasets in temporary folders; the baseline is never retrained.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from care_ml import config, dataset_run as dr, dataset_validation as dv, schema
from care_ml.model_registry import MODEL_KEYS, load_model
from tests.synthetic_data import make_records, write_csv

HB3 = "hemoglobin_third_trimester"


def frame(records, columns=None) -> pd.DataFrame:
    columns = columns or list(dict.fromkeys(k for r in records for k in r))
    return pd.DataFrame([[r.get(c) for c in columns] for r in records], columns=columns, dtype=object)


def row(v: dv.DatasetValidation, i: int) -> pd.Series:
    return v.rows.iloc[i]


def baseline_hashes() -> dict[str, str]:
    paths = [config.DATASET_PATH, config.DOCUMENTATION_DIR / "FEATURE_SCHEMA.md"]
    for d in (config.PROCESSED_DIR, config.MODELS_DIR, config.RESULTS_DIR):
        paths += sorted(p for p in d.rglob("*") if p.is_file())
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


class TestColumnsAndCells(unittest.TestCase):
    def setUp(self):
        self.records = make_records(12, seed=3)

    def test_valid_records_are_usable(self):
        v = dv.validate_records(frame(self.records))
        self.assertTrue(v.ok, v.errors)
        self.assertEqual(v.mode, dv.LABELLED)
        self.assertTrue(v.usable_mask.all())

    def test_missing_optional_columns_added_as_null_and_imputed(self):
        cols = [c for c in self.records[0] if c not in ("AUDIT_result", "bmi", "blood_group")]
        v = dv.validate_records(frame(self.records, cols))
        self.assertTrue(v.ok, v.errors)
        self.assertEqual(sorted(v.report["columns"]["missing_optional_columns"]), ["AUDIT_result", "blood_group", "bmi"])
        self.assertTrue(v.inputs[["AUDIT_result", "bmi", "blood_group"]].isna().all().all())
        self.assertTrue(v.usable_mask.all())
        self.assertIn("bmi", row(v, 0)["imputed_inputs"].split(","))

    def test_missing_essential_hemoglobin_column_is_a_dataset_error(self):
        cols = [c for c in self.records[0] if c != HB3]
        v = dv.validate_records(frame(self.records, cols))
        self.assertFalse(v.ok)
        self.assertIn(HB3, v.report["columns"]["missing_essential_columns"])

    def test_missing_cells_are_imputed_not_blocked(self):
        self.records[0]["bmi"] = ""
        self.records[0]["cervical_cytology_status"] = None
        v = dv.validate_records(frame(self.records))
        self.assertEqual(row(v, 0)["status"], dv.USABLE)
        self.assertEqual(set(row(v, 0)["imputed_inputs"].split(",")), {"bmi", "cervical_cytology_status"})
        self.assertTrue(np.isnan(v.inputs.iloc[0]["bmi"]))

    def test_missing_essential_hemoglobin_value_blocks_row(self):
        for i, col in enumerate(dv.ESSENTIAL_INPUTS):
            self.records[i][col] = ""
        v = dv.validate_records(frame(self.records))
        for i in range(3):
            self.assertEqual(row(v, i)["status"], dv.BLOCKED)
            self.assertIn("missing essential hemoglobin", row(v, i)["reasons"])
        self.assertEqual(row(v, 3)["status"], dv.USABLE)
        self.assertEqual(v.report["rows"]["blocked_missing_essential_hb"], 3)

    def test_invalid_values_block_rows_and_are_never_turned_into_missing(self):
        cases = {0: ("maternal_age", "forty", "invalid_type"), 1: ("maternal_age", 250, "out_of_range"),
                 2: ("tobacco_use", 7, "invalid_binary"), 3: ("blood_group", "Z+", "unknown_category"),
                 4: ("bmi", "nan", "invalid_type"), 5: (HB3, "abc", "invalid_type")}
        for i, (col, val, _) in cases.items():
            self.records[i][col] = val
        v = dv.validate_records(frame(self.records))
        problems = {(d["row"], d["column"]): d["problem"] for d in v.report["cells"]["invalid_cells"]}
        for i, (col, _, code) in cases.items():
            self.assertEqual(row(v, i)["status"], dv.BLOCKED)
            self.assertEqual(problems[(i + 1, col)], code)
            self.assertNotIn(col, row(v, i)["imputed_inputs"].split(","), "invalid value must not be imputed")
        self.assertEqual(v.report["cells"]["n_invalid_cells"], len(cases))

    def test_explicit_alias_mapping_and_no_fuzzy_matching(self):
        recs = [{("Age" if k == "maternal_age" else k): v for k, v in r.items()} for r in self.records]
        v = dv.validate_records(frame(recs))
        self.assertIn("Age", v.report["columns"]["unexpected_columns_ignored"])
        self.assertIn("maternal_age", v.report["columns"]["missing_optional_columns"])
        v2 = dv.validate_records(frame(recs), aliases={"Age": "maternal_age"})
        self.assertTrue(v2.ok, v2.errors)
        self.assertEqual(v2.report["columns"]["aliased"], {"Age": "maternal_age"})
        self.assertEqual(v2.inputs["maternal_age"].tolist(), [r["maternal_age"] for r in self.records])

    def test_bad_aliases_and_duplicate_headers_are_errors(self):
        self.assertFalse(dv.validate_records(frame(self.records), aliases={"Nope": "maternal_age"}).ok)
        self.assertFalse(dv.validate_records(frame(self.records), aliases={"bmi": "postpartum_hb_typo"}).ok)
        cols = list(self.records[0]) + ["bmi"]
        table = pd.DataFrame([[r.get(c) for c in cols] for r in self.records], columns=cols, dtype=object)
        v = dv.validate_records(table)
        self.assertFalse(v.ok)
        self.assertTrue(any("duplicate column headers" in e for e in v.errors))

    def test_leakage_and_unexpected_columns_reported_and_dropped(self):
        for r in self.records:
            r["delivery_type"] = "vaginal"
            r["patient_name"] = "x"
        v = dv.validate_records(frame(self.records))
        self.assertIn("delivery_type", v.report["columns"]["leakage_columns_dropped"])
        self.assertIn("patient_name", v.report["columns"]["unexpected_columns_ignored"])
        self.assertEqual(tuple(v.inputs.columns), schema.REQUIRED_INPUT_COLUMNS)

    def test_high_imputation_warns_and_insufficient_information_blocks(self):
        optional = list(dv.OPTIONAL_INPUTS)
        warn_n = int(len(optional) * config.IMPUTATION_WARN_FRACTION) + 1
        block_n = int(len(optional) * config.INSUFFICIENT_INFO_FRACTION) + 1
        for c in optional[:warn_n]:
            self.records[0][c] = ""
        for c in optional[:block_n]:
            self.records[1][c] = ""
        v = dv.validate_records(frame(self.records))
        self.assertEqual(row(v, 0)["status"], dv.USABLE)
        self.assertIn("more than", row(v, 0)["warnings"])
        self.assertEqual(row(v, 1)["status"], dv.BLOCKED)
        self.assertIn("insufficient information", row(v, 1)["reasons"])


class TestTargetAndDuplicates(unittest.TestCase):
    def setUp(self):
        self.records = make_records(12, seed=4)

    def test_missing_and_invalid_target_labels_are_excluded_not_imputed(self):
        self.records[0][config.TARGET_SOURCE_COLUMN] = ""
        self.records[0][config.TARGET_REFERENCE_COLUMN] = ""
        self.records[1][config.TARGET_SOURCE_COLUMN] = "low"
        self.records[2][config.TARGET_SOURCE_COLUMN] = 99
        v = dv.validate_records(frame(self.records))
        self.assertEqual([row(v, i)["target_status"] for i in range(3)], ["missing", "invalid", "invalid"])
        for i in range(3):
            self.assertEqual(row(v, i)["status"], dv.TARGET_EXCLUDED)
            self.assertTrue(np.isnan(v.target.iloc[i]))
        self.assertEqual(v.report["rows"]["target_excluded"], 3)
        self.assertEqual(int(v.usable_mask.sum()), 9)

    def test_target_follows_the_approved_definition(self):
        self.records[0][config.TARGET_SOURCE_COLUMN], self.records[0][config.TARGET_REFERENCE_COLUMN] = 9.99, 1
        self.records[1][config.TARGET_SOURCE_COLUMN], self.records[1][config.TARGET_REFERENCE_COLUMN] = 10.0, 0
        v = dv.validate_records(frame(self.records))
        self.assertEqual(v.target.iloc[:2].tolist(), [1.0, 0.0])

    def test_conflicting_supplied_target_is_excluded(self):
        self.records[0][config.TARGET_SOURCE_COLUMN] = 9.0
        self.records[0][config.TARGET_REFERENCE_COLUMN] = 0
        self.records[1][config.TARGET_REFERENCE_COLUMN] = 3
        v = dv.validate_records(frame(self.records))
        self.assertEqual(row(v, 0)["target_status"], "conflict")
        self.assertEqual(row(v, 1)["target_status"], "invalid_reference")
        self.assertEqual(row(v, 0)["status"], dv.TARGET_EXCLUDED)

    def test_labelled_mode_requires_postpartum_hemoglobin(self):
        cols = [c for c in self.records[0] if c != config.TARGET_SOURCE_COLUMN]
        self.assertEqual(dv.detect_mode(cols), dv.UNLABELLED)
        self.assertFalse(dv.validate_records(frame(self.records, cols), mode=dv.LABELLED).ok)

    def test_exact_duplicates_dropped_and_conflicting_ids_blocked(self):
        recs = self.records + [dict(self.records[0]), dict(self.records[1], bmi=40.0)]
        v = dv.validate_records(frame(recs))
        self.assertEqual(row(v, 12)["status"], dv.DUPLICATE_DROPPED)
        self.assertEqual(row(v, 0)["status"], dv.USABLE)
        self.assertEqual(row(v, 1)["status"], dv.BLOCKED)
        self.assertEqual(row(v, 13)["status"], dv.BLOCKED)
        self.assertEqual(v.report["rows"]["conflicting_patient_ids"], [self.records[1][config.ID_COLUMN]])
        self.assertEqual(v.report["rows"]["duplicates_dropped"], 1)

    def test_duplicates_without_id_column(self):
        recs = [{k: v for k, v in r.items() if k != config.ID_COLUMN} for r in self.records]
        v = dv.validate_records(frame(recs + [dict(recs[2])]))
        self.assertEqual(row(v, 12)["status"], dv.DUPLICATE_DROPPED)
        self.assertTrue(row(v, 0)[config.ID_COLUMN].startswith(dv.GENERATED_ID_PREFIX))


class TestRanking(unittest.TestCase):
    def test_f2_then_roc_auc_then_recall(self):
        scores = {"logistic_regression": {"f2": 0.70, "roc_auc": 0.95, "recall": 0.95},
                  "decision_tree": {"f2": 0.80, "roc_auc": 0.80, "recall": 0.90},
                  "random_forest": {"f2": 0.80, "roc_auc": 0.85, "recall": 0.90},
                  "bagging": {"f2": 0.80, "roc_auc": 0.85, "recall": 0.92},
                  "dummy": {"f2": 0.60, "roc_auc": 0.50, "recall": 1.0}}
        ranking = dr.rank_models(scores, "cv")
        self.assertEqual([r["model_key"] for r in ranking],
                         ["bagging", "random_forest", "decision_tree", "logistic_regression", "dummy"])
        self.assertEqual([r["rank"] for r in ranking], [1, 2, 3, 4, None])

    def test_dummy_never_wins_even_with_best_scores(self):
        scores = {k: {"f2": 0.5, "roc_auc": 0.6, "recall": 0.7} for k in MODEL_KEYS}
        scores["dummy"] = {"f2": 0.99, "roc_auc": 0.99, "recall": 1.0}
        ranking = dr.rank_models(scores, "cv")
        self.assertNotEqual(ranking[0]["model_key"], "dummy")
        self.assertFalse(ranking[-1]["eligible"])
        self.assertEqual(ranking[0]["exact_tie_with"], ["decision_tree", "random_forest", "bagging"])

    def test_logistic_regression_is_not_hardcoded(self):
        scores = {k: {"f2": 0.5, "roc_auc": 0.5, "recall": 0.5} for k in MODEL_KEYS}
        scores["decision_tree"]["f2"] = 0.9
        self.assertEqual(dr.rank_models(scores, "cv")[0]["model_key"], "decision_tree")


class TestRunFolders(unittest.TestCase):
    def test_run_folder_cannot_overlap_baseline(self):
        for protected in (config.MODELS_DIR, config.RESULTS_DIR, config.PROCESSED_DIR, config.PROCESSED_DIR.parent):
            with self.assertRaises(dr.DatasetRunError):
                dr.create_run_dir(protected)

    def test_run_folder_layout(self):
        tmp = Path(tempfile.mkdtemp(prefix="care_runs_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        run_id, run_dir = dr.create_run_dir(tmp, "x")
        self.assertEqual(run_dir.parent, tmp.resolve())
        self.assertEqual(sorted(p.name for p in run_dir.iterdir()), sorted(dr.SUBDIRS))


class TestLabelledAndUnlabelledRuns(unittest.TestCase):
    """One fast labelled run and one unlabelled run, shared by the tests below."""

    @classmethod
    def setUpClass(cls):
        cls.hashes_before = baseline_hashes()
        cls.runs_existed = config.RUNS_DIR.exists()
        cls.tmp = Path(tempfile.mkdtemp(prefix="care_dataset_runs_"))
        records = make_records(160, seed=7)
        records[0][config.TARGET_SOURCE_COLUMN] = ""            # excluded: missing target
        records[1][HB3] = ""                                     # blocked: missing essential Hb
        records.append(dict(records[5]))                         # dropped: exact duplicate
        cls.source = write_csv(records, cls.tmp / "upload.csv")
        cls.summary = dr.train_labelled_dataset(cls.source, runs_root=cls.tmp / "runs", fast=True, n_jobs=1)
        cls.run_dir = Path(cls.summary["run_dir"])
        unlabelled = [{k: v for k, v in r.items() if k not in dv.TARGET_COLUMNS} for r in records[:20]]
        unlabelled[3]["maternal_age"] = "forty"
        cls.unlabelled_source = write_csv(unlabelled, cls.tmp / "unlabelled.csv")
        cls.prediction = dr.predict_unlabelled_dataset(cls.unlabelled_source, runs_root=cls.tmp / "runs")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_excluded_records_reported(self):
        rows = self.summary["data_quality"]["rows"]
        self.assertEqual((rows["total"], rows["usable"]), (161, 158))
        self.assertEqual((rows["target_excluded"], rows["blocked"], rows["duplicates_dropped"]), (1, 1, 1))
        status = pd.read_csv(self.run_dir / "processed" / "row_status.csv")
        self.assertEqual(len(status), 161)

    def test_five_models_on_identical_test_records(self):
        test_ids = pd.read_csv(self.run_dir / "processed" / "test.csv", dtype={config.ID_COLUMN: str})[config.ID_COLUMN]
        for key in MODEL_KEYS:
            _, meta = load_model(key, self.run_dir / "models")
            self.assertEqual(meta["test_patient_ids"], test_ids.tolist())
            self.assertEqual(self.summary["test_metrics"][key]["n"], len(test_ids))
        comparison = pd.read_csv(self.run_dir / "results" / "model_comparison.csv")
        self.assertEqual(sorted(comparison["model_key"].unique()), sorted(MODEL_KEYS))
        for col in ("accuracy", "precision", "recall", "f1", "f2", "roc_auc", "TN", "FP", "FN", "TP"):
            self.assertIn(col, comparison.columns)
        cms = json.loads((self.run_dir / "results" / "confusion_matrices.json").read_text())
        for key in MODEL_KEYS:
            cm = cms[key]["operating_threshold"]
            self.assertEqual(sum(cm.values()), len(test_ids))

    def test_recommendation_from_cross_validation_and_never_dummy(self):
        rec = self.summary["recommended_model"]
        cv = self.summary["cross_validation_ranking"]
        self.assertEqual(rec["basis"], "cross-validation")
        self.assertEqual(rec["model_key"], cv[0]["model_key"])
        self.assertNotEqual(rec["model_key"], "dummy")
        self.assertTrue(all("cross-validation" in r["basis"] for r in cv))
        self.assertTrue(all("test set" in r["basis"] for r in self.summary["test_set_ranking"]))
        index = json.loads((self.run_dir / "models" / "model_index.json").read_text())
        self.assertEqual(index["recommended_model"]["model_key"], rec["model_key"])

    def test_no_leakage(self):
        train = pd.read_csv(self.run_dir / "processed" / "train.csv", dtype={config.ID_COLUMN: str})
        test = pd.read_csv(self.run_dir / "processed" / "test.csv", dtype={config.ID_COLUMN: str})
        self.assertFalse(set(train[config.ID_COLUMN]) & set(test[config.ID_COLUMN]))
        for df in (train, test):
            self.assertFalse(set(df.columns) & set(schema.LEAKAGE_COLUMNS))
        pipeline, _ = load_model("decision_tree", self.run_dir / "models")
        pre = pipeline.named_steps["preprocess"]
        self.assertEqual(pre.n_features_in_, len(schema.MODEL_FEATURES))
        numeric = pre.named_transformers_["numeric"]
        imputer = numeric.named_steps["impute"] if hasattr(numeric, "named_steps") else numeric
        expected = train.loc[:, list(schema.NUMERIC_FEATURES)].median().to_numpy()
        np.testing.assert_allclose(imputer.statistics_, expected)

    def test_all_outputs_inside_run_folder(self):
        for sub in dr.SUBDIRS:
            self.assertTrue((self.run_dir / sub).is_dir())
        self.assertEqual(len(list((self.run_dir / "models").glob("*.joblib"))), 5)
        for name in ("run_summary.json", "ranking.json", "metrics.json", "test_predictions.csv"):
            self.assertTrue((self.run_dir / "results" / name).is_file())
        self.assertTrue((self.run_dir / "input" / "upload.csv").is_file())
        self.assertEqual(config.RUNS_DIR.exists(), self.runs_existed, "tests must not write to backend/runs")

    def test_too_few_rows_per_class_is_refused(self):
        records = make_records(40, seed=1)
        for r in records:
            r[config.TARGET_SOURCE_COLUMN], r[config.TARGET_REFERENCE_COLUMN] = 12.0, 0
        records[0][config.TARGET_SOURCE_COLUMN], records[0][config.TARGET_REFERENCE_COLUMN] = 9.0, 1
        src = write_csv(records, self.tmp / "tiny.csv")
        with self.assertRaises(dr.DatasetRunError) as ctx:
            dr.train_labelled_dataset(src, runs_root=self.tmp / "runs", fast=True, n_jobs=1)
        self.assertIn("too few rows per class", str(ctx.exception))

    def test_unlabelled_returns_predictions_without_metrics(self):
        p = self.prediction
        self.assertFalse(p["metrics_available"])
        self.assertIsNone(p["best_model"])
        self.assertIn("cannot be calculated", p["metrics_explanation"])
        text = json.dumps({k: v for k, v in p.items() if k != "metrics_explanation"})
        for metric in ("accuracy", "precision", "roc_auc", "\"f1\"", "\"f2\"", "ranking", "recommended"):
            self.assertNotIn(metric, text)
        self.assertEqual(len(p["predictions"]), 20)
        blocked = [r for r in p["predictions"] if r["status"] != dv.USABLE]
        self.assertEqual({r["row"] for r in blocked}, {2, 4})       # missing Hb, invalid age
        for r in blocked:
            self.assertIsNone(r["probability_logistic_regression"])
        scored = [r for r in p["predictions"] if r["status"] == dv.USABLE]
        self.assertTrue(all(0 <= r["probability_logistic_regression"] <= 1 for r in scored))
        self.assertEqual(p["models_source"], "baseline (backend/models)")

    def test_zz_baseline_artifacts_unchanged(self):
        self.assertEqual(baseline_hashes(), self.hashes_before)


class TestBaselineConsistency(unittest.TestCase):
    def test_original_dataset_passes_and_gives_identical_features(self):
        """The general validator accepts the approved dataset unchanged and yields the same features."""
        from care_ml.features import build_feature_frame
        raw = dv.read_table(config.DATASET_PATH, config.DATASET_SHEET)
        v = dv.validate_records(raw)
        self.assertTrue(v.ok, v.errors)
        self.assertEqual(int(v.usable_mask.sum()), 5000)
        self.assertEqual(v.report["target"]["usable_positives"], config.EXPECTED_POSITIVES)
        features = build_feature_frame(v.inputs)
        features.index = v.patient_ids.to_numpy()
        train = pd.read_csv(config.TRAIN_CSV, dtype={config.ID_COLUMN: str}).set_index(config.ID_COLUMN)
        mine = features.loc[train.index, list(schema.MODEL_FEATURES)]
        pd.testing.assert_frame_equal(mine, train[list(schema.MODEL_FEATURES)], check_dtype=False,
                                      check_names=False)


if __name__ == "__main__":
    unittest.main()
