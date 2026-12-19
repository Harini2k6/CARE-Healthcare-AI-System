"""Uploaded datasets and isolated runs for the API, built on the Phase 4 workflow (care_ml.dataset_run).

* Uploads are stored under <runs_root>/uploads/<dataset_id>/ and validated with
  care_ml.dataset_validation. Validation never starts training.
* Labelled training runs in a background thread pool. The run folder is created first, so the run_id
  is returned at once. Progress is kept in <run_dir>/status.json (queued, running, completed, failed).
* Unlabelled prediction uses the five baseline models, read-only. It never computes metrics or names a
  best model.
* Run ids and dataset ids must match strict patterns, and their folders must sit directly under the
  runs root, so a request cannot reach any other folder.
* Responses never contain server file paths.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
import uuid
import zipfile
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

import pandas as pd
from sklearn.metrics import roc_curve

from care_ml import config
from care_ml.dataset_run import (NO_METRICS_EXPLANATION, DatasetRunError, create_run_dir,
                                 predict_unlabelled_dataset, train_labelled_dataset)
from care_ml.dataset_validation import (LABELLED, UNLABELLED, USABLE, DatasetInputError, read_table,
                                        validate_records)
from care_ml.model_registry import MODEL_KEYS, MODEL_SPECS

from .prediction_service import ModelLoadError, ModelStore

log = logging.getLogger("care.api.datasets")

RUN_ID_RE = re.compile(r"^\d{8}T\d{6}Z_(labelled|unlabelled)_[0-9a-f]{8}$")
DATASET_ID_RE = re.compile(r"^[0-9a-f]{32}$")
ALLOWED_EXTENSIONS = (".csv", ".xlsx")
QUEUED, RUNNING, COMPLETED, FAILED = "queued", "running", "completed", "failed"
MAX_LISTED_ROWS = 500
MAX_XLSX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
RUN_STORE_CACHE = 4


class ServiceError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    tmp.replace(path)


def _split(text) -> list[str]:
    if not isinstance(text, str) or not text:
        return []
    return [t for t in text.split("; ") if t]


def _items(text) -> list[str]:
    return [t for t in text.split(",") if t] if isinstance(text, str) else []


def _strip_paths(obj):
    """Drop keys that hold server paths (run_dir) from a structure before it is returned."""
    if isinstance(obj, dict):
        return {k: _strip_paths(v) for k, v in obj.items() if k not in ("run_dir",)}
    if isinstance(obj, list):
        return [_strip_paths(v) for v in obj]
    return obj


def _safe_filename(name: str | None) -> str:
    base = Path((name or "").replace("\\", "/")).name
    return re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:120] or "upload"


class DatasetService:
    def __init__(self, runs_root: Path, baseline_models_dir: Path, max_upload_bytes: int, max_rows: int,
                 fast_training: bool = False, n_jobs: int = -1, max_workers: int = 1):
        self.runs_root = Path(runs_root).resolve()
        self.uploads_root = self.runs_root / "uploads"
        self.baseline_models_dir = Path(baseline_models_dir)
        self.max_upload_bytes = max_upload_bytes
        self.max_rows = max_rows
        self.fast_training = fast_training
        self.n_jobs = n_jobs
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="care-run")
        self._jobs: dict[str, Future] = {}
        self._live: set[str] = set()          # synchronous prediction runs in progress
        self._lock = threading.Lock()
        self._stores: OrderedDict[str, ModelStore] = OrderedDict()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    # --------------------------------------------------------------------------------------------
    # Uploads and validation
    # --------------------------------------------------------------------------------------------
    def save_upload(self, filename: str | None, stream: BinaryIO, aliases_text: str | None) -> dict:
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ServiceError(415, f"unsupported file type {ext or '(none)'}; upload a .csv or .xlsx file")
        aliases = self._parse_aliases(aliases_text)
        dataset_id = uuid.uuid4().hex
        folder = self.uploads_root / dataset_id
        folder.mkdir(parents=True)
        stored = folder / f"dataset{ext}"
        try:
            size, digest = 0, hashlib.sha256()
            with open(stored, "wb") as out:
                while chunk := stream.read(1 << 20):
                    size += len(chunk)
                    if size > self.max_upload_bytes:
                        raise ServiceError(413, f"file is larger than the {self.max_upload_bytes // (1024 * 1024)} MB limit")
                    digest.update(chunk)
                    out.write(chunk)
            if size == 0:
                raise ServiceError(400, "the uploaded file is empty")
            self._check_content(stored, ext)
            try:
                raw = read_table(stored)
            except DatasetInputError as exc:
                raise ServiceError(400, f"the file could not be read: {exc}") from exc
            except Exception as exc:  # malformed CSV/XLSX of any kind
                raise ServiceError(400, f"the file could not be read as a {ext} table ({type(exc).__name__})") from exc
            if len(raw) > self.max_rows:
                raise ServiceError(413, f"the file has {len(raw)} rows; the limit is {self.max_rows}")
            validation = validate_records(raw, aliases)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        meta = {"dataset_id": dataset_id, "original_filename": _safe_filename(filename), "stored_as": stored.name,
                "extension": ext, "size_bytes": size, "sha256": digest.hexdigest(), "aliases": aliases,
                "sheet": raw.attrs.get("sheet"), "mode": validation.mode, "validation_ok": validation.ok,
                "uploaded_utc": _now()}
        _write_json(folder / "meta.json", meta)
        _write_json(folder / "validation.json", validation.report)
        validation.rows.to_csv(folder / "row_status.csv", index=False)
        return self._validation_response(meta, validation.report, validation.rows)

    @staticmethod
    def _parse_aliases(text: str | None) -> dict[str, str]:
        if text is None or not text.strip():
            return {}
        try:
            aliases = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ServiceError(400, "aliases must be a JSON object such as {\"Age\": \"maternal_age\"}") from exc
        if not isinstance(aliases, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in aliases.items()):
            raise ServiceError(400, "aliases must map source column names (strings) to CARE column names (strings)")
        return aliases

    @staticmethod
    def _check_content(path: Path, ext: str) -> None:
        if ext == ".xlsx":
            if not zipfile.is_zipfile(path):
                raise ServiceError(400, "the .xlsx file is not a valid Excel workbook")
            with zipfile.ZipFile(path) as zf:
                names = set(zf.namelist())
                if "xl/workbook.xml" not in names:
                    raise ServiceError(400, "the .xlsx file is not a valid Excel workbook")
                if sum(i.file_size for i in zf.infolist()) > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise ServiceError(413, "the workbook is too large when uncompressed")
        else:
            with open(path, "rb") as fh:
                head = fh.read(65536)
            if b"\x00" in head or head.startswith(b"PK\x03\x04"):
                raise ServiceError(400, "the .csv file contains binary data; upload a plain-text CSV")

    def _dataset_folder(self, dataset_id: str) -> Path:
        if not DATASET_ID_RE.match(dataset_id or ""):
            raise ServiceError(400, "invalid dataset id")
        folder = self.uploads_root / dataset_id
        if folder.resolve().parent != self.uploads_root or not (folder / "meta.json").is_file():
            raise ServiceError(404, "dataset not found")
        return folder

    def get_dataset(self, dataset_id: str) -> dict:
        folder = self._dataset_folder(dataset_id)
        rows = pd.read_csv(folder / "row_status.csv", dtype={config.ID_COLUMN: str}, keep_default_na=False)
        return self._validation_response(_read_json(folder / "meta.json"), _read_json(folder / "validation.json"), rows)

    @staticmethod
    def _validation_response(meta: dict, report: dict, rows: pd.DataFrame) -> dict:
        excluded = rows[rows["status"] != USABLE]
        warned = rows[rows["warnings"].astype(str).str.len() > 0]
        cells = report["cells"]
        return {
            "dataset_id": meta["dataset_id"],
            "file": {k: meta.get(k) for k in ("original_filename", "extension", "size_bytes", "sha256", "sheet")},
            "mode": meta["mode"],
            "validation_ok": meta["validation_ok"],
            "can_train": meta["validation_ok"] and meta["mode"] == LABELLED,
            "can_predict": meta["validation_ok"],
            "errors": report.get("errors", []),
            "column_mapping": report["columns"],
            "rows": report["rows"],
            "target": report.get("target"),
            "missing_values": cells["missing_by_input"],
            "invalid_cells": {"count": cells["n_invalid_cells"], "by_input": cells["invalid_by_input"],
                              "cells": cells["invalid_cells"], "truncated": cells["invalid_cells_truncated"]},
            "excluded_rows": {
                "count": int(len(excluded)), "truncated": len(excluded) > MAX_LISTED_ROWS,
                "rows": [{"row": int(r["row"]), "patient_id": r[config.ID_COLUMN], "status": r["status"],
                          "reasons": _split(r["reasons"])} for _, r in excluded.head(MAX_LISTED_ROWS).iterrows()]},
            "warnings": {
                "rows_with_warnings": int(len(warned)),
                "high_imputation_rows": report["rows"]["warned_high_imputation"], "truncated": len(warned) > MAX_LISTED_ROWS,
                "rows": [{"row": int(r["row"]), "patient_id": r[config.ID_COLUMN], "warnings": _split(r["warnings"]),
                          "imputed_inputs": _items(r["imputed_inputs"])} for _, r in warned.head(MAX_LISTED_ROWS).iterrows()]},
            "rules": report["rules"],
            "next_steps": ("POST /api/datasets/{id}/train to train the five models" if meta["validation_ok"] and meta["mode"] == LABELLED
                           else "POST /api/datasets/{id}/predict to score it with the baseline models" if meta["validation_ok"]
                           else "fix the errors listed and upload the file again"),
            "disclaimer": config.DISCLAIMER,
        }

    # --------------------------------------------------------------------------------------------
    # Run folders and status
    # --------------------------------------------------------------------------------------------
    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_RE.match(run_id or ""):
            raise ServiceError(400, "invalid run id")
        run_dir = self.runs_root / run_id
        if run_dir.resolve().parent != self.runs_root or not (run_dir / "status.json").is_file():
            raise ServiceError(404, "run not found")
        return run_dir

    def _set_status(self, run_dir: Path, **changes) -> dict:
        path = run_dir / "status.json"
        with self._lock:
            current = _read_json(path) if path.is_file() else {}
            current.update(changes, updated_utc=_now())
            _write_json(path, current)
        return current

    def _status_view(self, run_id: str, st: dict) -> dict:
        view = {k: st.get(k) for k in ("run_id", "mode", "status", "dataset_id", "source_file", "created_utc",
                                       "started_utc", "finished_utc", "error", "fast_mode")}
        if st.get("status") == COMPLETED:
            view["recommended_model"] = st.get("recommended_model")
            view["results_url"] = f"/api/runs/{run_id}/results"
        view["status_url"] = f"/api/runs/{run_id}"
        view["disclaimer"] = config.DISCLAIMER
        return view

    def run_status(self, run_id: str) -> dict:
        run_dir = self._run_dir(run_id)
        st = _read_json(run_dir / "status.json")
        if st.get("status") in (QUEUED, RUNNING) and run_id not in self._jobs and run_id not in self._live:
            st = self._set_status(run_dir, status=FAILED, finished_utc=_now(),
                                  error="interrupted: the server stopped before this run finished")
        return self._status_view(run_id, st)

    def list_runs(self) -> dict:
        runs = []
        if self.runs_root.is_dir():
            for d in sorted(self.runs_root.iterdir(), reverse=True):
                if d.is_dir() and RUN_ID_RE.match(d.name) and (d / "status.json").is_file():
                    runs.append(self.run_status(d.name))
        return {"n_runs": len(runs), "runs": runs, "disclaimer": config.DISCLAIMER}

    # --------------------------------------------------------------------------------------------
    # Labelled training (background)
    # --------------------------------------------------------------------------------------------
    def start_training(self, dataset_id: str) -> dict:
        folder = self._dataset_folder(dataset_id)
        meta = _read_json(folder / "meta.json")
        if meta["mode"] != LABELLED:
            raise ServiceError(409, "this dataset has no postpartum_hemoglobin outcome, so it cannot be used for "
                                    "training; use POST /api/datasets/{id}/predict instead")
        if not meta["validation_ok"]:
            raise ServiceError(409, "this dataset failed validation; fix the listed errors and upload it again")
        run_id, run_dir = create_run_dir(self.runs_root, "labelled")
        st = self._set_status(run_dir, run_id=run_id, mode=LABELLED, status=QUEUED, dataset_id=dataset_id,
                              source_file=meta["original_filename"], created_utc=_now(), fast_mode=self.fast_training)
        with self._lock:
            self._jobs[run_id] = self._executor.submit(self._train_job, run_id, run_dir, folder, meta)
        return self._status_view(run_id, st)

    def _train_job(self, run_id: str, run_dir: Path, folder: Path, meta: dict) -> None:
        self._set_status(run_dir, status=RUNNING, started_utc=_now())
        try:
            summary = train_labelled_dataset(folder / meta["stored_as"], meta["aliases"], runs_root=self.runs_root,
                                             fast=self.fast_training, n_jobs=self.n_jobs, run_dir=run_dir)
        except DatasetRunError as exc:
            self._set_status(run_dir, status=FAILED, finished_utc=_now(), error=str(exc))
            return
        except Exception as exc:  # never let one run affect the service or other runs
            log.error("run %s failed: %s", run_id, type(exc).__name__, exc_info=exc)
            self._set_status(run_dir, status=FAILED, finished_utc=_now(),
                             error=f"internal error during training ({type(exc).__name__})")
            return
        rec = summary["recommended_model"]
        self._set_status(run_dir, status=COMPLETED, finished_utc=_now(),
                         recommended_model={"model_key": rec["model_key"], "model": rec["model"], "basis": rec["basis"]})

    def wait(self, run_id: str, timeout: float | None = None) -> None:
        """Block until a background run ends (used by tests and scripts)."""
        future = self._jobs.get(run_id)
        if future is not None:
            future.result(timeout=timeout)

    # --------------------------------------------------------------------------------------------
    # Unlabelled prediction (baseline models, read-only)
    # --------------------------------------------------------------------------------------------
    def predict_dataset(self, dataset_id: str) -> dict:
        folder = self._dataset_folder(dataset_id)
        meta = _read_json(folder / "meta.json")
        run_id, run_dir = create_run_dir(self.runs_root, "unlabelled")
        self._live.add(run_id)
        try:
            return self._predict_in(run_id, run_dir, folder, meta, dataset_id)
        finally:
            self._live.discard(run_id)

    def _predict_in(self, run_id: str, run_dir: Path, folder: Path, meta: dict, dataset_id: str) -> dict:
        self._set_status(run_dir, run_id=run_id, mode=UNLABELLED, status=RUNNING, dataset_id=dataset_id,
                         source_file=meta["original_filename"], created_utc=_now(), started_utc=_now())
        try:
            predict_unlabelled_dataset(folder / meta["stored_as"], meta["aliases"], runs_root=self.runs_root,
                                       models_dir=self.baseline_models_dir, run_dir=run_dir)
        except DatasetRunError as exc:
            self._set_status(run_dir, status=FAILED, finished_utc=_now(), error=str(exc))
            raise ServiceError(422, f"{exc} (run {run_id})") from exc
        except Exception as exc:
            log.error("prediction run %s failed: %s", run_id, type(exc).__name__, exc_info=exc)
            self._set_status(run_dir, status=FAILED, finished_utc=_now(),
                             error=f"internal error during prediction ({type(exc).__name__})")
            raise ServiceError(500, "internal error during prediction") from exc
        self._set_status(run_dir, status=COMPLETED, finished_utc=_now())
        return self._unlabelled_results(run_id, run_dir)

    @staticmethod
    def _unlabelled_results(run_id: str, run_dir: Path) -> dict:
        summary = _read_json(run_dir / "results" / "run_summary.json")
        table = pd.read_csv(run_dir / "results" / "predictions.csv", dtype={config.ID_COLUMN: str}, keep_default_na=False)
        keys = list(summary["models_used"])
        accepted, not_scored = [], []
        for _, r in table.iterrows():
            base = {"row": int(r["row"]), "patient_id": r[config.ID_COLUMN]}
            if r["status"] == USABLE:
                accepted.append({**base, "warnings": _split(r["warnings"]), "imputed_inputs": _items(r["imputed_inputs"]),
                                 "n_imputed": int(r["n_imputed"]),
                                 "predictions": {k: {"model": summary["models_used"][k]["model"],
                                                     "probability": float(r[f"probability_{k}"]),
                                                     "predicted_class": int(r[f"predicted_class_{k}"]),
                                                     "operating_threshold": float(r[f"threshold_{k}"])} for k in keys}})
            else:
                not_scored.append({**base, "status": r["status"], "reasons": _split(r["reasons"])})
        return {
            "run_id": run_id, "mode": UNLABELLED, "status": COMPLETED,
            "metrics_available": False, "metrics_explanation": NO_METRICS_EXPLANATION, "best_model": None,
            "models_source": summary["models_source"], "models_used": summary["models_used"],
            "n_rows": int(len(table)), "n_predicted": summary["n_predicted"], "n_not_scored": summary["n_not_scored"],
            "note": summary.get("note"), "data_quality": _strip_paths(summary["data_quality"]),
            "predictions": accepted, "not_scored": not_scored, "disclaimer": config.DISCLAIMER,
        }

    # --------------------------------------------------------------------------------------------
    # Results
    # --------------------------------------------------------------------------------------------
    def run_results(self, run_id: str) -> dict:
        status = self.run_status(run_id)
        if status["status"] != COMPLETED:
            detail = f"run is {status['status']}; results are available once it has completed"
            if status["status"] == FAILED:
                detail = f"run failed: {status.get('error')}"
            raise ServiceError(409, detail)
        run_dir = self._run_dir(run_id)
        if status["mode"] == UNLABELLED:
            return self._unlabelled_results(run_id, run_dir)
        return self._labelled_results(run_id, run_dir, status)

    @staticmethod
    def _labelled_results(run_id: str, run_dir: Path, status: dict) -> dict:
        res = run_dir / "results"
        summary = _read_json(res / "run_summary.json")
        metrics = _read_json(res / "metrics.json")
        ranking = _read_json(res / "ranking.json")
        cms = _read_json(res / "confusion_matrices.json")
        preds = pd.read_csv(res / "test_predictions.csv", dtype={config.ID_COLUMN: str})
        rec = ranking["recommended_model"]
        models = {}
        roc = {}
        for key in MODEL_KEYS:
            meta = _read_json(run_dir / "models" / f"{key}_metadata.json")
            op = metrics[key]["oof_operating_threshold"]
            models[key] = {
                "model": MODEL_SPECS[key].display_name,
                "eligible_for_selection": key != "dummy",
                "is_recommended": key == rec["model_key"],
                "best_hyperparameters": meta["best_params"],
                "operating_threshold": op["threshold"],
                "threshold_rule": op["rule"], "threshold_target_recall": op["target_recall"],
                "threshold_target_met": op["target_met"],
                "cross_validation": metrics[key]["cv"],
                "out_of_fold_metrics_at_operating_threshold": op["oof_metrics"],
                "test_metrics": metrics[key]["test"],
                "confusion_matrices": cms[key],
            }
            fpr, tpr, _ = roc_curve(preds["y_true"], preds[f"proba_{key}"])
            roc[key] = {"fpr": fpr.round(5).tolist(), "tpr": tpr.round(5).tolist(),
                        "auc": metrics[key]["test"]["operating_threshold"]["roc_auc"]}
        return {
            "run_id": run_id, "mode": LABELLED, "status": COMPLETED,
            "dataset_id": status.get("dataset_id"), "source_file": summary.get("source_file"),
            "fast_mode": summary.get("fast_mode"), "metrics_available": True,
            "data_quality": _strip_paths(summary["data_quality"]),
            "class_counts": summary["class_counts"], "split": summary["split"],
            "selection": {
                "basis": "cross-validation",
                "description": "The recommended model is chosen on the training split only (out-of-fold "
                               "predictions); the test set plays no part in the choice.",
                "rule": rec["rule"], "recommended_model": rec,
                "cross_validation_ranking": ranking["cross_validation_ranking"],
            },
            "test_set_reporting": {
                "basis": "held-out test set",
                "description": ranking["note"],
                "test_set_ranking": ranking["test_set_ranking"],
                "test_set_winner": rec["test_set_winner"],
                "agrees_with_cross_validation_selection": rec["agrees_with_test_ranking"],
                "n_test_rows": summary["split"]["test"]["n"],
            },
            "models": models,
            "roc_curves": roc,
            "disclaimer": config.DISCLAIMER,
        }

    # --------------------------------------------------------------------------------------------
    # Run-aware model loading
    # --------------------------------------------------------------------------------------------
    def run_model_store(self, run_id: str) -> ModelStore:
        status = self.run_status(run_id)
        if status["mode"] != LABELLED:
            raise ServiceError(409, "only labelled runs have trained models; unlabelled runs use the baseline models")
        if status["status"] != COMPLETED:
            raise ServiceError(409, f"run is {status['status']}; its models are available once it has completed")
        with self._lock:
            store = self._stores.get(run_id)
            if store is not None:
                self._stores.move_to_end(run_id)
                return store
        try:
            store = ModelStore(self._run_dir(run_id) / "models", allow_fast_models=self.fast_training)
        except (ModelLoadError, FileNotFoundError, KeyError) as exc:
            raise ServiceError(409, f"the models of run {run_id} could not be loaded") from exc
        with self._lock:
            self._stores[run_id] = store
            while len(self._stores) > RUN_STORE_CACHE:
                self._stores.popitem(last=False)
        return store
