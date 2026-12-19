"""Phase 4 tests: the five classifiers, threshold selection, evaluation outputs and saved artefacts.

Training tests use a fast run (1 grid point, 2-fold CV) in a temporary folder, so they don't depend on
the full training run. Tests marked "production" check the real artefacts in backend/models and
backend/results, and are skipped if `python -m care_ml.train` / `evaluate` have not been run.
"""

import json
import math
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import BaggingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from care_ml import config, schema
from care_ml.evaluate import METRIC_NAMES, compute_metrics
from care_ml.model_registry import (MODEL_KEYS, MODEL_SPECS, build_pipeline, load_model, load_split,
                                    predict_risk)
from care_ml.train import select_threshold
from tests._shared import fast_training_run

EXPECTED_CLASSIFIERS = {"dummy": DummyClassifier, "logistic_regression": LogisticRegression,
                        "decision_tree": DecisionTreeClassifier, "random_forest": RandomForestClassifier,
                        "bagging": BaggingClassifier}


class TestRegistry(unittest.TestCase):
    def test_exactly_five_approved_algorithms(self):
        self.assertEqual(set(MODEL_KEYS), set(EXPECTED_CLASSIFIERS))
        for key, cls in EXPECTED_CLASSIFIERS.items():
            pipe = build_pipeline(key)
            self.assertIsInstance(pipe, Pipeline)
            self.assertEqual([name for name, _ in pipe.steps], ["preprocess", "classifier"])
            self.assertIs(type(pipe.named_steps["classifier"]), cls)

    def test_bagging_uses_decision_trees(self):
        self.assertIsInstance(build_pipeline("bagging").named_steps["classifier"].estimator, DecisionTreeClassifier)

    def test_fixed_random_seeds(self):
        for key in MODEL_KEYS:
            clf = build_pipeline(key).named_steps["classifier"]
            self.assertEqual(clf.get_params()["random_state"], config.RANDOM_SEED, key)

    def test_grids_only_tune_classifier_params(self):
        for spec in MODEL_SPECS.values():
            self.assertTrue(all(k.startswith("classifier__") for k in spec.param_grid))


class TestThresholdSelection(unittest.TestCase):
    def test_highest_threshold_meeting_target(self):
        y = np.array([1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0])
        p = np.array([.9, .8, .7, .6, .5, .45, .4, .35, .3, .1, .55, .2, .15, .05])
        r = select_threshold(y, p, 0.90)
        self.assertAlmostEqual(r["threshold"], 0.3)       # 9/10 positives have p >= 0.3
        self.assertTrue(r["target_met"])
        self.assertAlmostEqual(r["oof_recall"], 0.9)

    def test_unreachable_target_reports_highest_recall(self):
        y = np.array([1, 0, 1, 0])
        p = np.array([.8, .6, .4, .2])
        r = select_threshold(y, p, 1.01)
        self.assertFalse(r["target_met"])
        self.assertAlmostEqual(r["oof_recall"], 1.0)
        self.assertAlmostEqual(r["threshold"], 0.4)


class TestMetrics(unittest.TestCase):
    def test_known_confusion_matrix(self):
        y = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0]
        p = [.9, .8, .7, .2, .6, .1, .1, .1, .1, .1]
        m = compute_metrics(y, p, 0.5)
        self.assertEqual(m["confusion_matrix"], {"tn": 5, "fp": 1, "fn": 1, "tp": 3})
        self.assertAlmostEqual(m["accuracy"], 0.8)
        self.assertAlmostEqual(m["precision"], 0.75)
        self.assertAlmostEqual(m["recall"], 0.75)
        self.assertAlmostEqual(m["f1"], 0.75)
        self.assertAlmostEqual(m["f2"], 5 * .75 * .75 / (4 * .75 + .75))
        self.assertTrue(0 <= m["roc_auc"] <= 1)


class TestFastTraining(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out, cls.read_paths = fast_training_run()
        cls.X_test, cls.y_test, cls.test_ids = load_split(config.TEST_CSV)
        cls.X_train, cls.y_train, cls.train_ids = load_split(config.TRAIN_CSV)

    def test_all_five_models_train_and_save(self):
        for key in MODEL_KEYS:
            self.assertTrue((self.out / "models" / f"{key}.joblib").exists(), key)
            self.assertTrue((self.out / "models" / f"{key}_metadata.json").exists(), key)

    def test_all_five_models_predict_and_give_probabilities(self):
        for key in MODEL_KEYS:
            pipe, meta = load_model(key, self.out / "models")
            pred = pipe.predict(self.X_test)
            proba = pipe.predict_proba(self.X_test)
            self.assertEqual(pred.shape, (1250,))
            self.assertEqual(proba.shape, (1250, 2))
            self.assertTrue(np.allclose(proba.sum(axis=1), 1.0))
            self.assertTrue(((proba >= 0) & (proba <= 1)).all())
            risk = predict_risk(pipe, meta["operating_threshold"]["threshold"], self.X_test)
            self.assertEqual(set(risk["predicted_anemia"].unique()) <= {0, 1}, True)

    def test_no_test_data_used_during_training(self):
        test_path = str(config.TEST_CSV.resolve())
        self.assertNotIn(test_path, self.read_paths)
        self.assertIn(str(config.TRAIN_CSV.resolve()), self.read_paths)
        oof = pd.read_csv(self.out / "results" / "oof_predictions_train.csv", dtype={config.ID_COLUMN: str})
        self.assertEqual(len(oof), 3750)
        self.assertTrue(set(oof[config.ID_COLUMN]).isdisjoint(set(self.test_ids)))
        for key in MODEL_KEYS:
            meta = json.loads((self.out / "models" / f"{key}_metadata.json").read_text())
            self.assertEqual(meta["train_rows"], 3750)

    def test_thresholds_selected_from_training_oof_only(self):
        oof = pd.read_csv(self.out / "results" / "oof_predictions_train.csv", dtype={config.ID_COLUMN: str})
        for key in MODEL_KEYS:
            meta = json.loads((self.out / "models" / f"{key}_metadata.json").read_text())
            again = select_threshold(oof["y_true"], oof[f"oof_proba_{key}"], config.TARGET_RECALL)
            self.assertAlmostEqual(again["threshold"], meta["operating_threshold"]["threshold"], places=12)
            self.assertGreaterEqual(meta["operating_threshold"]["oof_recall"], config.TARGET_RECALL)
            self.assertEqual(meta["threshold_source"], "out-of-fold predictions on the training split only")

    def test_no_preprocessing_leakage_in_fitted_pipelines(self):
        train_medians = self.X_train[list(schema.NUMERIC_FEATURES)].median().to_numpy()
        all_means = pd.concat([self.X_train, self.X_test])[list(schema.NUMERIC_FEATURES)].mean().to_numpy()
        for key in MODEL_KEYS:
            pipe, _ = load_model(key, self.out / "models")
            numeric = pipe.named_steps["preprocess"].named_transformers_["numeric"]
            np.testing.assert_allclose(numeric.named_steps["impute"].statistics_, train_medians)
            if "scale" in numeric.named_steps:
                scaler = numeric.named_steps["scale"]
                np.testing.assert_allclose(scaler.mean_, self.X_train[list(schema.NUMERIC_FEATURES)].mean().to_numpy())
                self.assertFalse(np.allclose(scaler.mean_, all_means))
            self.assertEqual(pipe.named_steps["preprocess"].n_features_in_, 77)

    def test_all_seven_evaluation_outputs_for_every_model(self):
        metrics = json.loads((self.out / "results" / "metrics.json").read_text())
        self.assertEqual(metrics["disclaimer"], config.DISCLAIMER)
        for key in MODEL_KEYS:
            for which in ("default_threshold", "operating_threshold"):
                m = metrics["metrics"][key][which]
                for name in METRIC_NAMES:
                    self.assertTrue(math.isfinite(m[name]), f"{key} {which} {name}")
                cm = m["confusion_matrix"]
                self.assertEqual(set(cm), {"tn", "fp", "fn", "tp"})
                self.assertEqual(sum(cm.values()), 1250)
            self.assertEqual(metrics["metrics"][key]["default_threshold"]["threshold"], 0.5)
        rule = metrics["metrics"]["clinical_rule_hb_t3_lt_11"]["operating_threshold"]
        self.assertEqual(sum(rule["confusion_matrix"].values()), 1250)
        csv = pd.read_csv(self.out / "results" / "metrics.csv")
        self.assertEqual(len(csv), 5 * 2 + 1)
        for col in (*METRIC_NAMES, "TN", "FP", "FN", "TP", "disclaimer"):
            self.assertIn(col, csv.columns)
        self.assertFalse(csv[list(METRIC_NAMES) + ["TN", "FP", "FN", "TP"]].isna().any().any())

    def test_result_files_for_frontend(self):
        for name in ("metrics.csv", "metrics.json", "model_comparison.csv", "confusion_matrices.json",
                     "roc_curves.json", "false_negative_analysis.json", "false_negatives.csv",
                     "comparison_summary.json", "class_distribution.json", "test_predictions.csv",
                     "training_summary.json", "training_summary.csv", "oof_predictions_train.csv"):
            self.assertTrue((self.out / "results" / name).exists(), name)
        comp = pd.read_csv(self.out / "results" / "model_comparison.csv")
        self.assertEqual(len(comp), 6)  # five models + reference rule

    def test_reference_rule_matches_hand_calculation(self):
        metrics = json.loads((self.out / "results" / "metrics.json").read_text())
        rule = metrics["metrics"]["clinical_rule_hb_t3_lt_11"]["operating_threshold"]
        pred = (self.X_test["hemoglobin_third_trimester"] < 11.0).astype(int)
        self.assertEqual(rule["confusion_matrix"]["tp"], int(((pred == 1) & (self.y_test == 1)).sum()))
        self.assertEqual(rule["confusion_matrix"]["fn"], int(((pred == 0) & (self.y_test == 1)).sum()))

    def test_training_is_reproducible(self):
        from care_ml import train
        from sklearn.model_selection import RepeatedStratifiedKFold
        cv = RepeatedStratifiedKFold(n_splits=2, n_repeats=1, random_state=config.RANDOM_SEED)
        grid = {k: v[:1] for k, v in MODEL_SPECS["decision_tree"].param_grid.items()}
        _, _, oof1 = train.train_one("decision_tree", self.X_train, self.y_train, cv, n_jobs=1, param_grid=grid)
        _, _, oof2 = train.train_one("decision_tree", self.X_train, self.y_train, cv, n_jobs=1, param_grid=grid)
        np.testing.assert_array_equal(oof1, oof2)


@unittest.skipUnless((config.MODELS_DIR / "model_index.json").exists()
                     and (config.RESULTS_DIR / "test_predictions.csv").exists(),
                     "production artefacts not built yet")
class TestProductionArtefacts(unittest.TestCase):
    def test_saved_models_load_and_reproduce_saved_predictions(self):
        X_test, _, ids = load_split(config.TEST_CSV)
        saved = pd.read_csv(config.RESULTS_DIR / "test_predictions.csv", dtype={config.ID_COLUMN: str})
        self.assertEqual(list(saved[config.ID_COLUMN]), list(ids))
        for key in MODEL_KEYS:
            pipe, meta = load_model(key)
            proba = pipe.predict_proba(X_test)[:, 1]
            np.testing.assert_allclose(proba, saved[f"proba_{key}"], atol=1e-12)
            pred = (proba >= meta["operating_threshold"]["threshold"]).astype(int)
            np.testing.assert_array_equal(pred, saved[f"pred_{key}"])
            self.assertFalse(meta["fast_mode"])
            self.assertEqual(meta["cv"]["n_folds"], 25)
            self.assertEqual(meta["disclaimer"], config.DISCLAIMER)

    def test_production_thresholds_from_training_oof(self):
        oof = pd.read_csv(config.RESULTS_DIR / "oof_predictions_train.csv", dtype={config.ID_COLUMN: str})
        test_ids = set(pd.read_csv(config.TEST_CSV, dtype={config.ID_COLUMN: str})[config.ID_COLUMN])
        self.assertTrue(set(oof[config.ID_COLUMN]).isdisjoint(test_ids))
        for key in MODEL_KEYS:
            _, meta = load_model(key)
            again = select_threshold(oof["y_true"], oof[f"oof_proba_{key}"], config.TARGET_RECALL)
            self.assertAlmostEqual(again["threshold"], meta["operating_threshold"]["threshold"], places=12)

    def test_model_index_lists_five_models(self):
        index = json.loads((config.MODELS_DIR / "model_index.json").read_text())
        self.assertEqual(set(index["models"]), set(MODEL_KEYS))
        self.assertIn(index["recommended_model"]["model_key"], MODEL_KEYS)
        self.assertTrue((config.MODELS_DIR / "feature_schema.json").exists())


if __name__ == "__main__":
    unittest.main()
