"""Phase 5 tests: the CARE FastAPI backend (unittest + FastAPI TestClient).

The tests use the real saved artefacts in backend/models and backend/results. They are skipped if
`python -m care_ml.train` and `python -m care_ml.evaluate` have not been run.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from care_ml import config, schema
from care_ml.model_registry import MODEL_KEYS, load_model

HAVE_ARTEFACTS = ((config.MODELS_DIR / "model_index.json").is_file()
                  and (config.RESULTS_DIR / "metrics.json").is_file())

if HAVE_ARTEFACTS:
    from fastapi.testclient import TestClient

    from app.input_limits import EXAMPLE_PATIENT, NON_NULLABLE, NUMERIC_LIMITS
    from app.main import create_app
    from app.services.prediction_service import ModelLoadError

CLIENT = None
# The recommended (default) model is whatever the saved baseline model index says; never hardcoded.
BASELINE_RECOMMENDED = (json.loads((config.MODELS_DIR / "model_index.json").read_text(encoding="utf-8"))
                        ["recommended_model"]["model_key"] if HAVE_ARTEFACTS else None)


def setUpModule():
    global CLIENT
    if HAVE_ARTEFACTS:
        CLIENT = TestClient(create_app())
        CLIENT.__enter__()          # runs the lifespan: models and results are loaded once


def tearDownModule():
    if CLIENT is not None:
        CLIENT.__exit__(None, None, None)


def _predict(body, client=None):
    return (client or CLIENT).post("/api/predict", json=body)


def _patient(**changes):
    p = dict(EXAMPLE_PATIENT)
    p.update(changes)
    return p


def _dir_digest(path: Path) -> dict[str, str]:
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(path.iterdir()) if f.is_file()}


# Leak patterns: any absolute path (Windows drive or POSIX home), the local project root, patient ids.
_PATH_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/home/|/Users/|\\Users\\")
_PATIENT_ID_RE = re.compile(r"\bP\d{5}\b")


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found - run care_ml.train and care_ml.evaluate")
class TestStartup(unittest.TestCase):
    def test_api_starts_and_reports_health(self):
        r = CLIENT.get("/api/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["models_loaded"], sorted(MODEL_KEYS))
        self.assertEqual(body["default_model"], BASELINE_RECOMMENDED)
        self.assertEqual(body["disclaimer"], config.DISCLAIMER)

    def test_default_model_follows_model_index(self):
        """Swap the recommendation in a copy of the model index: the default must follow it."""
        tmp = Path(tempfile.mkdtemp(prefix="care_api_default_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        for f in config.MODELS_DIR.iterdir():
            if f.is_file():
                shutil.copy2(f, tmp / f.name)
        other = next(k for k in MODEL_KEYS if k not in ("dummy", BASELINE_RECOMMENDED))
        index = json.loads((tmp / "model_index.json").read_text(encoding="utf-8"))
        index["recommended_model"]["model_key"] = other
        (tmp / "model_index.json").write_text(json.dumps(index), encoding="utf-8")
        with TestClient(create_app(models_dir=tmp)) as client:
            self.assertEqual(client.get("/api/health").json()["default_model"], other)
            self.assertEqual(client.get("/api/models").json()["default_model"], other)
            for body in ({"patient": EXAMPLE_PATIENT}, {"model": None, "patient": EXAMPLE_PATIENT}):
                r = client.post("/api/predict", json=body)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.json()["model_key"], other)
                self.assertTrue(r.json()["is_recommended_model"])

    def test_all_five_models_loaded(self):
        store = CLIENT.app.state.model_store
        self.assertEqual(set(store.models), set(MODEL_KEYS))
        expected = {"dummy": "DummyClassifier", "logistic_regression": "LogisticRegression",
                    "decision_tree": "DecisionTreeClassifier", "random_forest": "RandomForestClassifier",
                    "bagging": "BaggingClassifier"}
        for key, cls in expected.items():
            self.assertEqual(type(store.models[key].pipeline.named_steps["classifier"]).__name__, cls)

    def test_dataset_routes_disabled_by_default(self):
        """BUG-03: the legacy dataset upload / training endpoints are not mounted unless enabled."""
        with mock.patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CARE_ENABLE_DATASET_ROUTES", None)
            with TestClient(create_app()) as client:
                paths = client.get("/openapi.json").json()["paths"]
                self.assertFalse([p for p in paths if p.startswith(("/api/datasets", "/api/runs"))])
                self.assertEqual(client.post("/api/datasets/x/train", json={}).status_code, 404)
                self.assertEqual(client.post("/api/datasets", json={}).status_code, 404)
                self.assertIsNone(client.app.state.dataset_service)
                self.assertEqual(client.get("/api/health").status_code, 200)
        with TestClient(create_app(enable_dataset_routes=True)) as client:
            self.assertIn("/api/datasets", client.get("/openapi.json").json()["paths"])

    def test_swagger_docs_and_openapi_examples(self):
        self.assertEqual(CLIENT.get("/docs").status_code, 200)
        spec = CLIENT.get("/openapi.json").json()
        for path in ("/api/predict", "/api/models", "/api/metrics", "/api/dashboard"):
            self.assertIn(path, spec["paths"])
        body = spec["paths"]["/api/predict"]["post"]["requestBody"]["content"]["application/json"]
        self.assertIn("recommended_model", body["examples"])
        patient_schema = spec["components"]["schemas"]["PatientInput"]
        self.assertEqual(len(patient_schema["properties"]), 73)
        self.assertEqual(set(patient_schema["required"]), set(schema.REQUIRED_INPUT_COLUMNS))
        self.assertFalse(patient_schema.get("additionalProperties", True))

    def test_refuses_to_start_without_models(self):
        empty = Path(tempfile.mkdtemp(prefix="care_api_empty_"))
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        with self.assertRaises(ModelLoadError):
            with TestClient(create_app(models_dir=empty)):
                pass

    def test_refuses_to_start_with_threshold_mismatch(self):
        tmp = Path(tempfile.mkdtemp(prefix="care_api_bad_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        for f in config.MODELS_DIR.iterdir():
            shutil.copy2(f, tmp / f.name)
        index = json.loads((tmp / "model_index.json").read_text(encoding="utf-8"))
        index["models"]["logistic_regression"]["operating_threshold"] = 0.123
        (tmp / "model_index.json").write_text(json.dumps(index), encoding="utf-8")
        with self.assertRaises(ModelLoadError):
            with TestClient(create_app(models_dir=tmp)):
                pass


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestPrediction(unittest.TestCase):
    def test_valid_prediction_with_default_model(self):
        r = _predict({"patient": EXAMPLE_PATIENT})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["model_key"], BASELINE_RECOMMENDED)
        self.assertTrue(body["is_recommended_model"])
        self.assertIn(body["predicted_class"], (0, 1))
        self.assertTrue(0.0 <= body["anemia_probability"] <= 1.0)
        self.assertEqual(body["disclaimer"], config.DISCLAIMER)
        self.assertEqual(body["imputed_inputs"], [])
        self.assertRegex(body["prediction_timestamp"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")
        for key in ("model", "operating_threshold", "threshold_source", "target_definition",
                    "prediction_time_point", "predicted_label", "warnings"):
            self.assertIn(key, body)

    def test_model_selection_all_five(self):
        probabilities = {}
        for key in MODEL_KEYS:
            r = _predict({"model": key, "patient": EXAMPLE_PATIENT})
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertEqual(body["model_key"], key)
            self.assertEqual(body["is_recommended_model"], key == BASELINE_RECOMMENDED)
            probabilities[key] = body["anemia_probability"]
        self.assertGreater(len(set(round(p, 10) for p in probabilities.values())), 1)
        self.assertTrue(any("baseline" in w for w in _predict({"model": "dummy", "patient": EXAMPLE_PATIENT}).json()["warnings"]))

    def test_thresholds_match_saved_metadata(self):
        index = json.loads((config.MODELS_DIR / "model_index.json").read_text(encoding="utf-8"))
        for key in MODEL_KEYS:
            _, meta = load_model(key)
            body = _predict({"model": key, "patient": EXAMPLE_PATIENT}).json()
            self.assertEqual(body["operating_threshold"], meta["operating_threshold"]["threshold"])
            self.assertEqual(body["operating_threshold"], index["models"][key]["operating_threshold"])
            self.assertEqual(body["predicted_class"], int(body["anemia_probability"] >= body["operating_threshold"]))

    def test_class_flips_at_the_threshold(self):
        # Low Hb should push the recommended model above its threshold, and good Hb should keep it below.
        low = _predict({"patient": _patient(hemoglobin_first_trimester=10.0, hemoglobin_second_trimester=9.2,
                                           hemoglobin_third_trimester=8.8)}).json()
        high = _predict({"patient": _patient(hemoglobin_first_trimester=14.5, hemoglobin_second_trimester=14.0,
                                            hemoglobin_third_trimester=14.0)}).json()
        self.assertEqual(low["predicted_class"], 1)
        self.assertEqual(high["predicted_class"], 0)
        self.assertGreater(low["anemia_probability"], high["anemia_probability"])

    def test_api_reproduces_saved_test_predictions_from_raw_inputs(self):
        """End to end: raw dataset values -> API -> FeatureBuilder -> pipeline must give the
        probabilities saved by the Phase 4 evaluation for the same test patients."""
        from tests._shared import raw_dataset
        saved = pd.read_csv(config.RESULTS_DIR / "test_predictions.csv", dtype={config.ID_COLUMN: str})
        raw = raw_dataset().set_index(config.ID_COLUMN)
        sample = saved.iloc[::125].head(10)          # 10 test patients spread over the file
        for _, row in sample.iterrows():
            values = raw.loc[row[config.ID_COLUMN], list(schema.REQUIRED_INPUT_COLUMNS)]
            patient = {}
            for name, v in values.items():
                if pd.isna(v):
                    patient[name] = None
                elif name in schema.CATEGORICAL_FEATURES:
                    patient[name] = str(v)
                else:
                    patient[name] = float(v)
            for key in MODEL_KEYS:
                r = _predict({"model": key, "patient": patient})
                self.assertEqual(r.status_code, 200, r.text)
                body = r.json()
                self.assertAlmostEqual(body["anemia_probability"], row[f"proba_{key}"], places=10)
                self.assertEqual(body["predicted_class"], int(row[f"pred_{key}"]))
                self.assertNotIn(row[config.ID_COLUMN], r.text)

    def test_binary_accepts_booleans_and_numeric_accepts_integers(self):
        r = _predict({"patient": _patient(tobacco_use=False, RhD=True, maternal_age=29, bmi=24)})
        self.assertEqual(r.status_code, 200, r.text)


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestValidation(unittest.TestCase):
    def assert422(self, body, field=None, error_type=None):
        r = _predict(body)
        self.assertEqual(r.status_code, 422, r.text)
        payload = r.json()
        self.assertEqual(payload["disclaimer"], config.DISCLAIMER)
        if field is not None:
            matches = [e for e in payload["errors"] if e["field"] == field]
            self.assertTrue(matches, f"no error reported for {field}: {payload['errors']}")
            if error_type:
                self.assertIn(error_type, [e["type"] for e in matches])
        return payload

    def test_missing_single_feature(self):
        p = _patient()
        del p["hemoglobin_third_trimester"]
        payload = self.assert422({"patient": p}, "hemoglobin_third_trimester", "missing")
        self.assertIn("missing required field", payload["detail"])

    def test_missing_all_features(self):
        payload = self.assert422({"patient": {}})
        self.assertEqual(sum(e["type"] == "missing" for e in payload["errors"]), 73)

    def test_missing_patient_object_and_empty_body(self):
        self.assert422({"model": "logistic_regression"}, "patient", "missing")
        r = CLIENT.post("/api/predict", content=b"", headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 422)
        r = CLIENT.post("/api/predict", content=b"{not json", headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 422)

    def test_null_in_optional_feature_is_imputed(self):
        r = _predict({"patient": _patient(AUDIT_result=None, cervical_cytology_status=None, visit6_weight_kg=None)})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(set(body["imputed_inputs"]), {"AUDIT_result", "cervical_cytology_status", "visit6_weight_kg"})
        self.assertTrue(any("imputed" in w for w in body["warnings"]))

    def test_null_hemoglobin_rejected(self):
        for name in NON_NULLABLE:
            payload = self.assert422({"patient": _patient(**{name: None})}, name)
            self.assertIn("null", [e for e in payload["errors"] if e["field"] == name][0]["message"])

    def test_numeric_out_of_range(self):
        self.assert422({"patient": _patient(hemoglobin_third_trimester=45.0)}, "hemoglobin_third_trimester",
                       "less_than_equal")
        self.assert422({"patient": _patient(maternal_age=-3)}, "maternal_age", "greater_than_equal")
        self.assert422({"patient": _patient(visit1_weight_kg=900)}, "visit1_weight_kg", "less_than_equal")

    def test_numeric_wrong_type(self):
        self.assert422({"patient": _patient(bmi="24.2")}, "bmi")
        self.assert422({"patient": _patient(bmi=True)}, "bmi")
        self.assert422({"patient": _patient(bmi=[24.2])}, "bmi")

    def test_non_finite_numbers_rejected(self):
        raw = json.dumps({"patient": _patient(bmi=float("nan"))})   # Python writes the NaN token
        r = CLIENT.post("/api/predict", content=raw.encode(), headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 422, r.text)

    def test_invalid_categorical_value(self):
        self.assert422({"patient": _patient(blood_group="C")}, "blood_group", "literal_error")
        self.assert422({"patient": _patient(blood_group="o")}, "blood_group")
        self.assert422({"patient": _patient(cervical_cytology_status="missing")}, "cervical_cytology_status")

    def test_invalid_binary_value(self):
        for bad in (2, -1, 0.5, "1", "yes"):
            self.assert422({"patient": _patient(tobacco_use=bad)}, "tobacco_use")

    def test_unexpected_fields_rejected(self):
        self.assert422({"patient": _patient(patient_id="P00002")}, "patient_id", "extra_forbidden")
        self.assert422({"patient": _patient(postpartum_hemoglobin=9.5)}, "postpartum_hemoglobin", "extra_forbidden")
        # The server computes the engineered features; clients may not supply them.
        self.assert422({"patient": _patient(hb_min_antenatal=11.0)}, "hb_min_antenatal", "extra_forbidden")
        self.assert422({"patient": EXAMPLE_PATIENT, "threshold": 0.1}, "threshold", "extra_forbidden")

    def test_unknown_model_rejected(self):
        # null is not listed: it means "use the recommended model" (see test_default_model_follows_model_index).
        for bad in ("svm", "Logistic Regression", ""):
            self.assert422({"model": bad, "patient": EXAMPLE_PATIENT}, "model")

    def test_errors_do_not_echo_submitted_values(self):
        r = _predict({"patient": _patient(patient_id="P12345", maternal_age=999)})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("P12345", r.text)
        self.assertNotIn("999", r.text)

    def test_wrong_method_and_unknown_route(self):
        self.assertEqual(CLIENT.get("/api/predict").status_code, 405)
        self.assertEqual(CLIENT.get("/api/nothing").status_code, 404)


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestModelsEndpoint(unittest.TestCase):
    def test_models_match_saved_metadata(self):
        body = CLIENT.get("/api/models").json()
        self.assertEqual(body["n_models"], 5)
        self.assertEqual([m["model_key"] for m in body["models"]], list(MODEL_KEYS))
        self.assertEqual(body["recommended_model"]["model_key"], BASELINE_RECOMMENDED)
        self.assertEqual(body["default_model"], BASELINE_RECOMMENDED)
        self.assertEqual(body["disclaimer"], config.DISCLAIMER)
        for entry in body["models"]:
            _, meta = load_model(entry["model_key"])
            self.assertEqual(entry["model"], meta["model"])
            self.assertEqual(entry["best_hyperparameters"], meta["best_params"])
            self.assertEqual(entry["cross_validation"]["roc_auc_mean"], meta["cv"]["roc_auc_mean"])
            self.assertEqual(entry["cross_validation"]["roc_auc_std"], meta["cv"]["roc_auc_std"])
            self.assertEqual(entry["cross_validation"]["n_folds"], 25)
            self.assertEqual(entry["operating_threshold"], meta["operating_threshold"]["threshold"])
            self.assertEqual(entry["is_recommended"], entry["model_key"] == BASELINE_RECOMMENDED)


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestMetricsEndpoint(unittest.TestCase):
    def test_metrics_match_saved_results(self):
        saved = json.loads((config.RESULTS_DIR / "metrics.json").read_text(encoding="utf-8"))["metrics"]
        body = CLIENT.get("/api/metrics").json()
        self.assertEqual(body["disclaimer"], config.DISCLAIMER)
        self.assertEqual([m["model_key"] for m in body["models"]], list(MODEL_KEYS))
        for entry in body["models"]:
            s = saved[entry["model_key"]]
            self.assertEqual(entry["operating_threshold"], s["operating_threshold"]["threshold"])
            for which in ("operating_threshold", "default_threshold"):
                got = entry[f"{which}_results"]
                for metric in ("accuracy", "precision", "recall", "f1", "f2", "roc_auc", "threshold"):
                    self.assertEqual(got[metric], s[which][metric], f"{entry['model_key']} {which} {metric}")
                self.assertEqual(got["confusion_matrix"], s[which]["confusion_matrix"])
                self.assertEqual(set(got["confusion_matrix"]), {"tn", "fp", "fn", "tp"})
            self.assertEqual(entry["default_threshold_results"]["threshold"], 0.5)
        rule = body["clinical_reference_rule"]
        self.assertEqual(rule["results"]["recall"], saved["clinical_rule_hb_t3_lt_11"]["operating_threshold"]["recall"])

    def test_metrics_match_csv(self):
        csv = pd.read_csv(config.RESULTS_DIR / "metrics.csv")
        body = CLIENT.get("/api/metrics").json()
        for entry in body["models"]:
            rows = csv[csv["model_key"] == entry["model_key"]]
            self.assertEqual(len(rows), 2, entry["model_key"])
            for _, row in rows.iterrows():
                kind = "default_threshold" if row["threshold_type"].startswith("default") else "operating_threshold"
                got = entry[f"{kind}_results"]
                self.assertTrue(math.isclose(got["threshold"], row["threshold"], abs_tol=1e-12))
                for metric in ("accuracy", "precision", "recall", "f1", "f2", "roc_auc"):
                    self.assertAlmostEqual(got[metric], row[metric], places=12)
                for cell in ("tn", "fp", "fn", "tp"):
                    self.assertEqual(got["confusion_matrix"][cell], int(row[cell.upper()]))


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestDashboardEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = CLIENT.get("/api/dashboard").json()

    def test_complete_sections(self):
        for key in ("total_patients", "class_distribution", "train_test_distribution", "model_comparison",
                    "confusion_matrices", "roc_curves", "false_negative_analysis", "recommended_model",
                    "clinical_reference_rule", "disclaimer"):
            self.assertIn(key, self.body)
        self.assertEqual(self.body["disclaimer"], config.DISCLAIMER)

    def test_pie_chart_class_distribution(self):
        pie = self.body["class_distribution"]
        self.assertEqual(pie["chart"], "pie")
        counts = {s["class"]: s["count"] for s in pie["all"]["slices"]}
        self.assertEqual(counts[1], config.EXPECTED_POSITIVES)
        self.assertEqual(sum(counts.values()), self.body["total_patients"])
        self.assertAlmostEqual(sum(s["fraction"] for s in pie["all"]["slices"]), 1.0)
        tt = self.body["train_test_distribution"]
        train = pd.read_csv(config.TRAIN_CSV, usecols=[config.TARGET_NAME])[config.TARGET_NAME]
        test = pd.read_csv(config.TEST_CSV, usecols=[config.TARGET_NAME])[config.TARGET_NAME]
        self.assertEqual(tt["train"]["total"], len(train))
        self.assertEqual(tt["test"]["total"], len(test))
        self.assertEqual({s["class"]: s["count"] for s in tt["train"]["slices"]}[1], int(train.sum()))
        self.assertEqual({s["class"]: s["count"] for s in tt["test"]["slices"]}[1], int(test.sum()))
        self.assertEqual(tt["train"]["total"] + tt["test"]["total"], self.body["total_patients"])

    def test_five_models_in_every_chart(self):
        self.assertEqual([m["model_key"] for m in self.body["model_comparison"]["models"]], list(MODEL_KEYS))
        self.assertTrue(set(MODEL_KEYS) <= set(self.body["confusion_matrices"]["models"]))
        self.assertEqual(set(self.body["roc_curves"]["models"]), set(MODEL_KEYS))
        for curve in self.body["roc_curves"]["models"].values():
            self.assertEqual(len(curve["fpr"]), len(curve["tpr"]))
        self.assertTrue(set(MODEL_KEYS) <= set(self.body["false_negative_analysis"]["models"]))

    def test_values_match_saved_files(self):
        fna = json.loads((config.RESULTS_DIR / "false_negative_analysis.json").read_text(encoding="utf-8"))
        cms = json.loads((config.RESULTS_DIR / "confusion_matrices.json").read_text(encoding="utf-8"))
        for key in MODEL_KEYS:
            self.assertEqual(self.body["false_negative_analysis"]["models"][key]["fn"],
                             fna["operating_threshold_fn_analysis"][key]["fn"])
            self.assertEqual(self.body["confusion_matrices"]["models"][key], cms["confusion_matrices"][key])
        self.assertEqual(self.body["recommended_model"]["model_key"], BASELINE_RECOMMENDED)
        self.assertIn("Hb", self.body["clinical_reference_rule"]["name"])


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestNoRetrainingAndSecurity(unittest.TestCase):
    def test_no_fit_called_during_requests(self):
        from sklearn.compose import ColumnTransformer
        from sklearn.dummy import DummyClassifier
        from sklearn.ensemble import BaggingClassifier, RandomForestClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.tree import DecisionTreeClassifier

        def forbidden(*_a, **_k):
            raise AssertionError("fit called during an API request")

        targets = [(Pipeline, "fit"), (Pipeline, "fit_transform"), (ColumnTransformer, "fit"),
                   (ColumnTransformer, "fit_transform"), (LogisticRegression, "fit"), (DecisionTreeClassifier, "fit"),
                   (RandomForestClassifier, "fit"), (BaggingClassifier, "fit"), (DummyClassifier, "fit")]
        patches = [mock.patch.object(cls, name, side_effect=forbidden) for cls, name in targets]
        for p in patches:
            p.start()
        try:
            for key in MODEL_KEYS:
                r = _predict({"model": key, "patient": EXAMPLE_PATIENT})
                self.assertEqual(r.status_code, 200, r.text)
            for path in ("/api/models", "/api/metrics", "/api/dashboard"):
                self.assertEqual(CLIENT.get(path).status_code, 200)
        finally:
            for p in patches:
                p.stop()

    def test_saved_models_unchanged_by_requests(self):
        before = _dir_digest(config.MODELS_DIR)
        results_before = _dir_digest(config.RESULTS_DIR)
        for key in MODEL_KEYS:
            _predict({"model": key, "patient": EXAMPLE_PATIENT})
        for path in ("/api/models", "/api/metrics", "/api/dashboard"):
            CLIENT.get(path)
        self.assertEqual(_dir_digest(config.MODELS_DIR), before)
        self.assertEqual(_dir_digest(config.RESULTS_DIR), results_before)

    def test_in_memory_models_unchanged_by_requests(self):
        store = CLIENT.app.state.model_store
        lr = store.models["logistic_regression"].pipeline.named_steps["classifier"]
        coef = lr.coef_.copy()
        for _ in range(3):
            _predict({"patient": EXAMPLE_PATIENT})
        np.testing.assert_array_equal(lr.coef_, coef)

    def test_no_paths_or_patient_ids_in_any_response(self):
        bad = _patient(maternal_age=500)
        responses = [CLIENT.get(p) for p in ("/api/health", "/api/models", "/api/metrics", "/api/dashboard",
                                              "/openapi.json")]
        responses += [_predict({"model": k, "patient": EXAMPLE_PATIENT}) for k in MODEL_KEYS]
        responses.append(_predict({"patient": bad}))
        root = str(config.PROJECT_ROOT)
        for r in responses:
            text = r.text
            self.assertIsNone(_PATH_RE.search(text), f"path-like text in {r.request.url}")
            self.assertNotIn(root, text)
            self.assertNotIn(root.replace("\\", "/"), text)
            self.assertIsNone(_PATIENT_ID_RE.search(text), f"patient id in {r.request.url}")
            self.assertNotIn("patient_ids_sha256", text)
            self.assertNotIn(".joblib", text)

    def test_internal_errors_are_generic(self):
        client = TestClient(create_app(), raise_server_exceptions=False)
        with client:
            secret = str(config.MODELS_DIR / "logistic_regression.joblib")
            with mock.patch.object(client.app.state.model_store, "predict",
                                   side_effect=RuntimeError(f"cannot read {secret}")):
                r = _predict({"patient": EXAMPLE_PATIENT}, client)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.json()["detail"], "Internal server error")
        self.assertNotIn(secret, r.text)


@unittest.skipUnless(HAVE_ARTEFACTS, "trained models/results not found")
class TestInputLimits(unittest.TestCase):
    def test_limits_cover_every_numeric_input(self):
        numeric_inputs = {n for n in schema.REQUIRED_INPUT_COLUMNS
                          if n in schema.ENGINEERING_SOURCE_ONLY or schema.FEATURE_SPECS[n].kind == schema.NUMERIC}
        self.assertEqual(set(NUMERIC_LIMITS), numeric_inputs)
        self.assertEqual(set(EXAMPLE_PATIENT), set(schema.REQUIRED_INPUT_COLUMNS))

    def test_limits_never_reject_dataset_values(self):
        from tests._shared import raw_dataset
        raw = raw_dataset()
        for name, (lo, hi, _unit) in NUMERIC_LIMITS.items():
            values = pd.to_numeric(raw[name], errors="coerce").dropna()
            self.assertGreaterEqual(values.min(), lo, name)
            self.assertLessEqual(values.max(), hi, name)
            if name in NON_NULLABLE:
                self.assertEqual(int(raw[name].isna().sum()), 0, f"{name} has missing values in the dataset")
        for name, levels in schema.CATEGORY_LEVELS.items():
            self.assertTrue(set(raw[name].dropna().astype(str)) <= set(levels), name)


if __name__ == "__main__":
    unittest.main()
