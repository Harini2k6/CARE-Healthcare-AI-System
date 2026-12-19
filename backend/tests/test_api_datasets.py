"""Dataset upload, background runs, results, unlabelled prediction and run-aware models (API).

Runs use small synthetic datasets, fast training (1 grid point, 2-fold CV) and a temporary runs folder.
The baseline models are only ever read.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

from care_ml import config
from care_ml.model_registry import MODEL_KEYS
from tests.synthetic_data import make_interaction_records, make_records
from tests.test_dataset_runs import baseline_hashes

HAVE_ARTEFACTS = (config.MODELS_DIR / "model_index.json").is_file() and (config.RESULTS_DIR / "metrics.json").is_file()
if HAVE_ARTEFACTS:
    from fastapi.testclient import TestClient

    from app.input_limits import EXAMPLE_PATIENT
    from app.main import create_app

CLIENT = None
TMP: Path | None = None
HASHES_BEFORE: dict = {}
RUNS_EXISTED = config.RUNS_DIR.exists()
PATH_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/home/|/Users/|\\Users\\|care_api_runs_")


def setUpModule():
    global CLIENT, TMP, HASHES_BEFORE
    if not HAVE_ARTEFACTS:
        return
    HASHES_BEFORE = baseline_hashes()
    TMP = Path(tempfile.mkdtemp(prefix="care_api_runs_"))
    CLIENT = TestClient(create_app(runs_dir=TMP / "runs", fast_training=True, training_n_jobs=1,
                                   enable_dataset_routes=True))   # off by default (BUG-03)
    CLIENT.__enter__()


def tearDownModule():
    if CLIENT is not None:
        CLIENT.__exit__(None, None, None)
    if TMP is not None:
        shutil.rmtree(TMP, ignore_errors=True)


def csv_bytes(records: list[dict], columns: list[str] | None = None) -> bytes:
    columns = columns or list(dict.fromkeys(k for r in records for k in r))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in records:
        w.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    return buf.getvalue().encode("utf-8")


def upload(content: bytes, name: str = "data.csv", aliases: str | None = None):
    data = {"aliases": aliases} if aliases is not None else None
    return CLIENT.post("/api/datasets", files={"file": (name, content, "application/octet-stream")}, data=data)


def service():
    return CLIENT.app.state.dataset_service


def wait_for(run_id: str, timeout: float = 240) -> dict:
    """Poll the status endpoint as a client would, until the run ends."""
    deadline = time.time() + timeout
    seen = set()
    while time.time() < deadline:
        body = CLIENT.get(f"/api/runs/{run_id}").json()
        seen.add(body["status"])
        if body["status"] in ("completed", "failed"):
            body["_seen"] = seen
            return body
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish in {timeout}s")


def assert_clean(test: unittest.TestCase, response) -> None:
    test.assertEqual(response.json()["disclaimer"], config.DISCLAIMER)
    test.assertIsNone(PATH_RE.search(response.text), "response leaks a server path")


@unittest.skipUnless(HAVE_ARTEFACTS, "baseline models/results not found")
class TestUploadAndValidation(unittest.TestCase):
    def test_labelled_upload_returns_validation_summary(self):
        records = make_records(30, seed=21)
        records[0]["bmi"] = ""                                   # missing cell -> imputed
        records[1]["hemoglobin_third_trimester"] = ""            # missing essential Hb -> excluded
        records[2]["maternal_age"] = "forty"                     # invalid cell -> excluded
        records[3]["postpartum_hemoglobin"] = ""                 # missing target -> excluded
        for r in records:
            r["delivery_type"] = "vaginal"                       # leakage column -> dropped
        r = upload(csv_bytes(records))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        assert_clean(self, r)
        self.assertEqual(body["mode"], "labelled")
        self.assertTrue(body["validation_ok"] and body["can_train"] and body["can_predict"])
        self.assertEqual(body["rows"]["total"], 30)
        self.assertEqual(body["rows"]["usable"], 27)
        self.assertEqual(body["excluded_rows"]["count"], 3)
        self.assertEqual({x["row"] for x in body["excluded_rows"]["rows"]}, {2, 3, 4})
        self.assertEqual(body["invalid_cells"]["count"], 1)
        self.assertEqual(body["invalid_cells"]["cells"][0]["problem"], "invalid_type")
        self.assertEqual(body["missing_values"]["bmi"], 1)
        self.assertIn("delivery_type", body["column_mapping"]["leakage_columns_dropped"])
        self.assertIn("bmi", next(w for w in body["warnings"]["rows"] if w["row"] == 1)["imputed_inputs"])
        again = CLIENT.get(f"/api/datasets/{body['dataset_id']}")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["rows"], body["rows"])
        self.assertEqual(again.json()["excluded_rows"], body["excluded_rows"])

    def test_validation_never_starts_training(self):
        before = len(list((TMP / "runs").glob("*_labelled_*"))) if (TMP / "runs").exists() else 0
        upload(csv_bytes(make_records(20, seed=22)))
        self.assertEqual(len(list((TMP / "runs").glob("*_labelled_*"))), before)

    def test_aliases(self):
        records = [{("Age" if k == "maternal_age" else k): v for k, v in rec.items()} for rec in make_records(10, 23)]
        body = upload(csv_bytes(records), aliases=json.dumps({"Age": "maternal_age"})).json()
        self.assertEqual(body["column_mapping"]["aliased"], {"Age": "maternal_age"})
        self.assertNotIn("maternal_age", body["column_mapping"]["missing_optional_columns"])
        self.assertEqual(upload(csv_bytes(records), aliases="{not json").status_code, 400)
        self.assertEqual(upload(csv_bytes(records), aliases='["Age"]').status_code, 400)

    def test_missing_required_column_fails_validation_and_blocks_training(self):
        records = make_records(20, 24)
        cols = [c for c in records[0] if c != "hemoglobin_first_trimester"]
        body = upload(csv_bytes(records, cols)).json()
        self.assertFalse(body["validation_ok"])
        self.assertFalse(body["can_train"])
        self.assertTrue(any("hemoglobin" in e for e in body["errors"]))
        r = CLIENT.post(f"/api/datasets/{body['dataset_id']}/train")
        self.assertEqual(r.status_code, 409)
        assert_clean(self, r)

    def test_invalid_files(self):
        good = csv_bytes(make_records(5, 25))
        self.assertEqual(upload(good, "data.txt").status_code, 415)
        self.assertEqual(upload(good, "data").status_code, 415)
        self.assertEqual(upload(b"", "data.csv").status_code, 400)
        self.assertEqual(upload(b"a,b\x00,c\n1,2", "data.csv").status_code, 400)
        self.assertEqual(upload(b"this is not a workbook", "data.xlsx").status_code, 400)
        self.assertEqual(upload(b"a,b\n1,2,3\n", "data.csv").status_code, 400)       # more cells than header
        r = upload(b"x,y\n1,2\n", "data.csv")                                       # readable, but no CARE columns
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["validation_ok"])
        r = CLIENT.post("/api/datasets")
        self.assertEqual(r.status_code, 422)

    def test_size_and_row_limits(self):
        svc = service()
        old_bytes, old_rows = svc.max_upload_bytes, svc.max_rows
        try:
            svc.max_upload_bytes = 1000
            self.assertEqual(upload(csv_bytes(make_records(10, 26))).status_code, 413)
            svc.max_upload_bytes, svc.max_rows = old_bytes, 5
            self.assertEqual(upload(csv_bytes(make_records(10, 26))).status_code, 413)
        finally:
            svc.max_upload_bytes, svc.max_rows = old_bytes, old_rows
        leftovers = [d for d in (TMP / "runs" / "uploads").iterdir() if not (d / "meta.json").is_file()]
        self.assertEqual(leftovers, [], "rejected uploads must not leave files behind")

    def test_xlsx_upload_of_the_approved_dataset(self):
        r = upload(config.DATASET_PATH.read_bytes(), "baseline.xlsx")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["validation_ok"], body["errors"])
        self.assertEqual(body["file"]["sheet"], config.DATASET_SHEET)
        self.assertEqual(body["rows"]["usable"], 5000)
        self.assertEqual(body["target"]["usable_positives"], config.EXPECTED_POSITIVES)

    def test_invalid_dataset_ids(self):
        self.assertEqual(CLIENT.get("/api/datasets/not-an-id").status_code, 400)
        self.assertEqual(CLIENT.get("/api/datasets/" + "0" * 32).status_code, 404)
        self.assertEqual(CLIENT.post("/api/datasets/..%2F..%2Fmodels/train").status_code, 404)
        self.assertEqual(CLIENT.post("/api/datasets/" + "a" * 31 + "/predict").status_code, 400)


@unittest.skipUnless(HAVE_ARTEFACTS, "baseline models/results not found")
class TestLabelledRuns(unittest.TestCase):
    """Two labelled runs on different data; each picks its own winner from its own CV ranking."""

    @classmethod
    def setUpClass(cls):
        cls.linear = upload(csv_bytes(make_records(160, seed=7))).json()["dataset_id"]
        cls.interaction = upload(csv_bytes(make_interaction_records(200, seed=2))).json()["dataset_id"]
        cls.start_a = CLIENT.post(f"/api/datasets/{cls.linear}/train")
        cls.start_b = CLIENT.post(f"/api/datasets/{cls.interaction}/train")
        cls.run_a, cls.run_b = cls.start_a.json()["run_id"], cls.start_b.json()["run_id"]
        cls.status_a, cls.status_b = wait_for(cls.run_a), wait_for(cls.run_b)
        cls.res_a = CLIENT.get(f"/api/runs/{cls.run_a}/results")
        cls.res_b = CLIENT.get(f"/api/runs/{cls.run_b}/results")

    def test_training_returns_run_id_immediately(self):
        for start in (self.start_a, self.start_b):
            self.assertEqual(start.status_code, 202)
            body = start.json()
            self.assertRegex(body["run_id"], r"^\d{8}T\d{6}Z_labelled_[0-9a-f]{8}$")
            self.assertIn(body["status"], ("queued", "running"))
            self.assertEqual(body["status_url"], f"/api/runs/{body['run_id']}")
            assert_clean(self, start)

    def test_status_polling_reaches_completed(self):
        for st in (self.status_a, self.status_b):
            self.assertEqual(st["status"], "completed", st.get("error"))
            self.assertTrue(st["started_utc"] and st["finished_utc"])
            self.assertIsNone(st["error"])
        self.assertEqual(self.status_a["results_url"], f"/api/runs/{self.run_a}/results")

    def test_results_have_all_five_models(self):
        self.assertEqual(self.res_a.status_code, 200, self.res_a.text)
        assert_clean(self, self.res_a)
        body = self.res_a.json()
        self.assertTrue(body["metrics_available"])
        self.assertEqual(list(body["models"]), list(MODEL_KEYS))
        n_test = body["split"]["test"]["n"]
        for key, m in body["models"].items():
            for t in ("operating_threshold", "default_threshold"):
                tm = m["test_metrics"][t]
                for metric in ("accuracy", "precision", "recall", "f1", "f2", "roc_auc"):
                    self.assertIn(metric, tm)
                self.assertEqual(sum(m["confusion_matrices"][t].values()), n_test)
            self.assertEqual(m["test_metrics"]["operating_threshold"]["threshold"], m["operating_threshold"])
            roc = body["roc_curves"][key]
            self.assertEqual(len(roc["fpr"]), len(roc["tpr"]))
            self.assertEqual((roc["fpr"][0], roc["fpr"][-1]), (0.0, 1.0))
        self.assertFalse(body["models"]["dummy"]["eligible_for_selection"])

    def test_cv_selection_separate_from_test_reporting(self):
        for res in (self.res_a, self.res_b):
            body = res.json()
            sel, rep = body["selection"], body["test_set_reporting"]
            self.assertEqual(sel["basis"], "cross-validation")
            self.assertEqual(rep["basis"], "held-out test set")
            self.assertEqual(sel["recommended_model"]["model_key"], sel["cross_validation_ranking"][0]["model_key"])
            self.assertNotEqual(sel["recommended_model"]["model_key"], "dummy")
            self.assertTrue(all("cross-validation" in r["basis"] for r in sel["cross_validation_ranking"]))
            self.assertTrue(all("test set" in r["basis"] for r in rep["test_set_ranking"]))
            self.assertEqual(rep["test_set_winner"], rep["test_set_ranking"][0]["model_key"])
            recommended = [k for k, m in body["models"].items() if m["is_recommended"]]
            self.assertEqual(recommended, [sel["recommended_model"]["model_key"]])

    def test_two_runs_pick_different_winners(self):
        win_a = self.res_a.json()["selection"]["recommended_model"]["model_key"]
        win_b = self.res_b.json()["selection"]["recommended_model"]["model_key"]
        self.assertNotEqual(win_a, win_b)
        self.assertEqual(win_b, "decision_tree")
        self.assertEqual(self.status_a["recommended_model"]["model_key"], win_a)
        self.assertEqual(self.status_b["recommended_model"]["model_key"], win_b)

    def test_run_models_are_isolated(self):
        a = CLIENT.post(f"/api/runs/{self.run_a}/predict", json={"patient": EXAMPLE_PATIENT})
        b = CLIENT.post(f"/api/runs/{self.run_b}/predict", json={"patient": EXAMPLE_PATIENT})
        self.assertEqual(a.status_code, 200, a.text)
        assert_clean(self, a)
        self.assertEqual(a.json()["run_id"], self.run_a)
        self.assertEqual(a.json()["model_key"], self.res_a.json()["selection"]["recommended_model"]["model_key"])
        self.assertEqual(b.json()["model_key"], "decision_tree")
        self.assertTrue(a.json()["is_recommended_model"] and b.json()["is_recommended_model"])
        same_a = CLIENT.post(f"/api/runs/{self.run_a}/predict", json={"model": "random_forest", "patient": EXAMPLE_PATIENT})
        same_b = CLIENT.post(f"/api/runs/{self.run_b}/predict", json={"model": "random_forest", "patient": EXAMPLE_PATIENT})
        base = CLIENT.post("/api/predict", json={"model": "random_forest", "patient": EXAMPLE_PATIENT})
        probs = {same_a.json()["anemia_probability"], same_b.json()["anemia_probability"], base.json()["anemia_probability"]}
        self.assertEqual(len(probs), 3, "each run (and the baseline) must use its own models")
        for run in (self.run_a, self.run_b):
            index = json.loads((TMP / "runs" / run / "models" / "model_index.json").read_text())
            self.assertEqual(index["run_id"], run)

    def test_run_listing(self):
        body = CLIENT.get("/api/runs").json()
        ids = {r["run_id"] for r in body["runs"]}
        self.assertTrue({self.run_a, self.run_b} <= ids)


@unittest.skipUnless(HAVE_ARTEFACTS, "baseline models/results not found")
class TestRunLifecycle(unittest.TestCase):
    def test_queued_status_and_results_unavailable_until_completed(self):
        dataset_id = upload(csv_bytes(make_records(120, seed=31))).json()["dataset_id"]
        gate = threading.Event()
        blocker = service()._executor.submit(gate.wait, 60)          # occupy the single worker
        try:
            start = CLIENT.post(f"/api/datasets/{dataset_id}/train").json()
            run_id = start["run_id"]
            self.assertEqual(CLIENT.get(f"/api/runs/{run_id}").json()["status"], "queued")
            r = CLIENT.get(f"/api/runs/{run_id}/results")
            self.assertEqual(r.status_code, 409)
            self.assertIn("queued", r.json()["detail"])
            self.assertEqual(CLIENT.post(f"/api/runs/{run_id}/predict", json={"patient": EXAMPLE_PATIENT}).status_code, 409)
        finally:
            gate.set()
            blocker.result()
        self.assertEqual(wait_for(run_id)["status"], "completed")
        self.assertEqual(CLIENT.get(f"/api/runs/{run_id}/results").status_code, 200)

    def test_failed_run_is_reported_and_does_not_affect_other_runs(self):
        records = make_records(40, seed=32)
        for r in records:
            r["postpartum_hemoglobin"], r["postpartum_anemia"] = 12.0, 0
        records[0]["postpartum_hemoglobin"], records[0]["postpartum_anemia"] = 9.0, 1
        bad = upload(csv_bytes(records)).json()
        self.assertTrue(bad["validation_ok"])                       # valid rows, but only one anaemic patient
        good = upload(csv_bytes(make_records(120, seed=33))).json()
        bad_run = CLIENT.post(f"/api/datasets/{bad['dataset_id']}/train").json()["run_id"]
        good_run = CLIENT.post(f"/api/datasets/{good['dataset_id']}/train").json()["run_id"]
        failed = wait_for(bad_run)
        self.assertEqual(failed["status"], "failed")
        self.assertIn("too few rows per class", failed["error"])
        r = CLIENT.get(f"/api/runs/{bad_run}/results")
        self.assertEqual(r.status_code, 409)
        self.assertIn("failed", r.json()["detail"])
        self.assertEqual(wait_for(good_run)["status"], "completed")
        self.assertEqual(CLIENT.get("/api/health").json()["status"], "ok")

    def test_unexpected_error_in_a_run_is_contained(self):
        from unittest import mock

        from app.services import dataset_service
        dataset_id = upload(csv_bytes(make_records(60, seed=34))).json()["dataset_id"]
        with mock.patch.object(dataset_service, "train_labelled_dataset", side_effect=RuntimeError("boom C:\\secret")):
            run_id = CLIENT.post(f"/api/datasets/{dataset_id}/train").json()["run_id"]
            status = wait_for(run_id)
        self.assertEqual(status["status"], "failed")
        self.assertEqual(status["error"], "internal error during training (RuntimeError)")

    def test_interrupted_run_is_reported_as_failed(self):
        run_dir = TMP / "runs" / "20260101T000000Z_labelled_0badc0de"
        for sub in ("input", "processed", "models", "results"):
            (run_dir / sub).mkdir(parents=True)
        (run_dir / "status.json").write_text(json.dumps({"run_id": run_dir.name, "mode": "labelled", "status": "running"}))
        body = CLIENT.get(f"/api/runs/{run_dir.name}").json()
        self.assertEqual(body["status"], "failed")
        self.assertIn("interrupted", body["error"])

    def test_invalid_run_ids(self):
        for bad in ("bad_id", "20260101T000000Z_labelled_XYZ", "uploads", "20260101T000000Z_other_deadbeef"):
            r = CLIENT.get(f"/api/runs/{bad}")
            self.assertEqual(r.status_code, 400, bad)
            assert_clean(self, r)
        self.assertEqual(CLIENT.get("/api/runs/20260101T000000Z_labelled_deadbeef").status_code, 404)
        self.assertEqual(CLIENT.get("/api/runs/20260101T000000Z_labelled_deadbeef/results").status_code, 404)
        self.assertIn(CLIENT.get("/api/runs/..%2F..%2Fmodels").status_code, (400, 404))
        self.assertIn(CLIENT.get("/api/runs/%2E%2E/results").status_code, (400, 404))


@unittest.skipUnless(HAVE_ARTEFACTS, "baseline models/results not found")
class TestUnlabelledPrediction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        records = [{k: v for k, v in r.items() if not k.startswith("postpartum")} for r in make_records(25, seed=41)]
        records[4]["hemoglobin_second_trimester"] = ""        # blocked
        records[6]["blood_group"] = "Z+"                       # blocked
        records[8]["AUDIT_result"] = ""                         # imputed
        cls.upload = upload(csv_bytes(records)).json()
        cls.response = CLIENT.post(f"/api/datasets/{cls.upload['dataset_id']}/predict")
        cls.body = cls.response.json()

    def test_upload_is_unlabelled(self):
        self.assertEqual(self.upload["mode"], "unlabelled")
        self.assertFalse(self.upload["can_train"])
        self.assertTrue(self.upload["can_predict"])
        self.assertEqual(CLIENT.post(f"/api/datasets/{self.upload['dataset_id']}/train").status_code, 409)

    def test_predictions_for_every_accepted_row(self):
        self.assertEqual(self.response.status_code, 200, self.response.text)
        assert_clean(self, self.response)
        b = self.body
        self.assertEqual((b["n_rows"], b["n_predicted"], b["n_not_scored"]), (25, 23, 2))
        self.assertEqual({r["row"] for r in b["not_scored"]}, {5, 7})
        for row in b["predictions"]:
            self.assertEqual(list(row["predictions"]), list(MODEL_KEYS))
            for p in row["predictions"].values():
                self.assertTrue(0 <= p["probability"] <= 1)
                self.assertEqual(p["predicted_class"], int(p["probability"] >= p["operating_threshold"]))
        row9 = next(r for r in b["predictions"] if r["row"] == 9)
        self.assertIn("AUDIT_result", row9["imputed_inputs"])
        self.assertTrue(row9["warnings"])

    def test_no_metrics_and_no_best_model(self):
        b = self.body
        self.assertFalse(b["metrics_available"])
        self.assertIsNone(b["best_model"])
        self.assertIn("cannot be calculated", b["metrics_explanation"])
        text = json.dumps({k: v for k, v in b.items() if k != "metrics_explanation"})
        for word in ("accuracy", "precision", "roc_auc", "\"f1\"", "\"f2\"", "ranking", "recommended", "test_set"):
            self.assertNotIn(word, text)
        self.assertEqual(b["models_source"], "baseline (backend/models)")

    def test_baseline_models_used_and_matches_single_prediction(self):
        row = self.body["predictions"][0]
        thresholds = {k: CLIENT.get("/api/models").json()["models"][i]["operating_threshold"] for i, k in enumerate(MODEL_KEYS)}
        for k, p in row["predictions"].items():
            self.assertEqual(p["operating_threshold"], thresholds[k])

    def test_stored_run_results_and_status(self):
        run_id = self.body["run_id"]
        self.assertRegex(run_id, r"_unlabelled_")
        self.assertEqual(CLIENT.get(f"/api/runs/{run_id}").json()["status"], "completed")
        again = CLIENT.get(f"/api/runs/{run_id}/results").json()
        self.assertEqual(again["predictions"], self.body["predictions"])
        self.assertFalse(again["metrics_available"])
        self.assertEqual(CLIENT.post(f"/api/runs/{run_id}/predict", json={"patient": EXAMPLE_PATIENT}).status_code, 409)


@unittest.skipUnless(HAVE_ARTEFACTS, "baseline models/results not found")
class TestZZBaselineUnchanged(unittest.TestCase):
    def test_baseline_artifacts_unchanged_and_runs_isolated(self):
        self.assertEqual(baseline_hashes(), HASHES_BEFORE)
        self.assertEqual(config.RUNS_DIR.exists(), RUNS_EXISTED, "tests must not write to backend/runs")
        runs = [d for d in (TMP / "runs").iterdir() if d.name != "uploads"]
        self.assertTrue(runs)
        for d in runs:
            self.assertEqual(sorted(p.name for p in d.iterdir() if p.is_dir()), ["input", "models", "processed", "results"])


if __name__ == "__main__":
    unittest.main()
