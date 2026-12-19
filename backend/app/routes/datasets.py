"""Uploaded datasets and isolated runs (Phase 4 dataset-run workflow).

    POST /api/datasets                      upload a CSV/XLSX and validate it (never trains)
    GET  /api/datasets/{dataset_id}         the stored validation report
    POST /api/datasets/{dataset_id}/train   start a labelled training run in the background (202)
    POST /api/datasets/{dataset_id}/predict score every accepted row with the five baseline models
    GET  /api/runs                          all runs and their status
    GET  /api/runs/{run_id}                 status: queued | running | completed | failed
    GET  /api/runs/{run_id}/results         results of a completed run
    POST /api/runs/{run_id}/predict         score one patient with a completed run's own models
"""

from __future__ import annotations

from fastapi import APIRouter, Body, File, Form, HTTPException, Request, UploadFile

from ..input_limits import EXAMPLE_PATIENT
from ..schemas import ErrorResponse, PredictionRequest, RunPredictionResponse
from ..services.dataset_service import DatasetService, ServiceError

router = APIRouter(prefix="/api")

_ERRORS = {400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}
_DISCLAIMER = "\n\n**Trained on synthetic data - not for clinical use.**"


def _service(request: Request) -> DatasetService:
    return request.app.state.dataset_service


def _call(fn, *args):
    try:
        return fn(*args)
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/datasets", tags=["datasets"], summary="Upload and validate a dataset",
    responses={**_ERRORS, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
    description=(
        "Upload a `.csv` or `.xlsx` file (multipart field `file`). An optional `aliases` form field maps "
        "source column names to CARE names as a JSON object, e.g. `{\"Age\": \"maternal_age\"}`; there is no "
        "automatic or fuzzy matching.\n\n"
        "The file is validated only: nothing is trained. The response lists the column mapping, missing "
        "values, invalid cells, excluded rows and warnings. A file with a `postpartum_hemoglobin` column is "
        "**labelled** (it can be trained on); otherwise it is **unlabelled** (prediction only)." + _DISCLAIMER),
)
def upload_dataset(request: Request, file: UploadFile = File(...), aliases: str | None = Form(None)) -> dict:
    service = _service(request)
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > service.max_upload_bytes + 1024 * 1024:
        raise HTTPException(413, f"file is larger than the {service.max_upload_bytes // (1024 * 1024)} MB limit")
    return _call(service.save_upload, file.filename, file.file, aliases)


@router.get("/datasets/{dataset_id}", tags=["datasets"], summary="Validation report of an uploaded dataset",
            responses=_ERRORS)
def get_dataset(request: Request, dataset_id: str) -> dict:
    return _call(_service(request).get_dataset, dataset_id)


@router.post(
    "/datasets/{dataset_id}/train", tags=["runs"], status_code=202, responses=_ERRORS,
    summary="Start a labelled training run (background)",
    description=(
        "Starts training the five approved models on a validated labelled dataset and returns the `run_id` "
        "at once (HTTP 202). Poll `GET /api/runs/{run_id}` until the status is `completed` or `failed`.\n\n"
        "The run uses the Phase 4 workflow in its own folder: stratified split, the existing grids and "
        "pipelines, preprocessing refitted inside every CV fold, out-of-fold operating thresholds, and all "
        "five models scored on the same test rows. The recommended model is chosen by the cross-validation "
        "ranking (out-of-fold F2, then CV ROC-AUC, then recall); Dummy is never eligible." + _DISCLAIMER),
)
def start_training(request: Request, dataset_id: str) -> dict:
    return _call(_service(request).start_training, dataset_id)


@router.post(
    "/datasets/{dataset_id}/predict", tags=["runs"], responses={**_ERRORS, 422: {"model": ErrorResponse}},
    summary="Predict every row with the baseline models (no metrics)",
    description=(
        "Scores every accepted row with each of the five **baseline** models and returns the probability, "
        "predicted class, warnings and imputed inputs per row. Rows that fail validation are listed with "
        "their reasons and are not scored.\n\n"
        "Without known outcomes no performance can be measured: the response always has "
        "`metrics_available: false` and `best_model: null`." + _DISCLAIMER),
)
def predict_dataset(request: Request, dataset_id: str) -> dict:
    return _call(_service(request).predict_dataset, dataset_id)


@router.get("/runs", tags=["runs"], summary="All runs and their status")
def list_runs(request: Request) -> dict:
    return _call(_service(request).list_runs)


@router.get("/runs/{run_id}", tags=["runs"], summary="Run status", responses=_ERRORS,
            description="`queued`, `running`, `completed` or `failed` (with the reason)." + _DISCLAIMER)
def run_status(request: Request, run_id: str) -> dict:
    return _call(_service(request).run_status, run_id)


@router.get(
    "/runs/{run_id}/results", tags=["runs"], summary="Results of a completed run", responses=_ERRORS,
    description=(
        "**Labelled runs:** for all five models, the test metrics at the operating threshold and at 0.50, "
        "confusion matrices, ROC curves, thresholds and CV results; `selection` holds the "
        "cross-validation ranking and the recommended model, and `test_set_reporting` holds the separate "
        "test-set ranking, which is never used for selection.\n\n"
        "**Unlabelled runs:** the stored row-wise predictions, with `metrics_available: false`.\n\n"
        "Returns 409 until the run has completed." + _DISCLAIMER),
)
def run_results(request: Request, run_id: str) -> dict:
    return _call(_service(request).run_results, run_id)


@router.post(
    "/runs/{run_id}/predict", tags=["runs"], response_model=RunPredictionResponse, responses=_ERRORS,
    summary="Predict one patient with a run's own models",
    description=(
        "Same request as `POST /api/predict`, but scored with the models of one completed labelled run. "
        "`model` defaults to that run's recommended model. Models from different runs are never mixed."
        + _DISCLAIMER),
)
def run_predict(request: Request, run_id: str,
                payload: PredictionRequest = Body(..., openapi_examples={
                    "default": {"summary": "Run's recommended model", "value": {"patient": EXAMPLE_PATIENT}}})) -> dict:
    store = _call(_service(request).run_model_store, run_id)
    key = payload.model or store.recommended_key
    return {**store.predict(key, payload.patient.model_dump()), "run_id": run_id}
