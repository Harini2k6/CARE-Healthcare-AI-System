"""CARE - Clinical Anemia Risk Evaluation: FastAPI application.

Start it from the backend directory:

    uvicorn app.main:app --host 127.0.0.1 --port 8000

Swagger UI is at /docs and ReDoc at /redoc.

The saved models and results are loaded once at startup, from backend/models and backend/results,
or from the CARE_MODELS_DIR and CARE_RESULTS_DIR environment variables when they are set. If
anything is missing or inconsistent, the app refuses to start rather than serving partial results.

The frontend is manual-entry only, so the legacy dataset upload / training endpoints
(/api/datasets..., /api/runs...) are DISABLED by default: their router is not mounted and no
training service is started. An administrator who needs them can enable them explicitly:

    set CARE_ENABLE_DATASET_ROUTES=1          (Windows cmd; PowerShell: $env:CARE_ENABLE_DATASET_ROUTES="1")
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

or, in code, create_app(enable_dataset_routes=True). When enabled, uploaded datasets and their runs
live under backend/runs (or CARE_RUNS_DIR). Upload limits: CARE_MAX_UPLOAD_MB (default 20) and
CARE_MAX_UPLOAD_ROWS (default 100000).
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from care_ml import config

from . import __version__
from .routes import datasets, metrics, models, prediction
from .services.dataset_service import DatasetService
from .services.metrics_service import ResultsStore
from .services.prediction_service import ModelStore

log = logging.getLogger("care.api")

DESCRIPTION = f"""
Predicts **postpartum anemia** (postpartum Hb < 10.0 g/dL) from pregnancy data available
**after Consultation 6 (34-36 weeks), before delivery** (Scenario B).

* Five trained models: Dummy, Logistic Regression, Decision Tree, Random Forest and Bagging. The
  recommended (default) model is read from the saved model index: see `GET /api/models`.
* Every prediction uses the model's stored operating threshold.
* Evaluation metrics and dashboard data are read from the saved Phase 4 results.

**{config.DISCLAIMER}**
"""

DATASETS_DESCRIPTION = """
* New datasets (enabled with CARE_ENABLE_DATASET_ROUTES): upload and validate (`/api/datasets`), train
  the five models on a labelled dataset in its own isolated run (`/api/datasets/{id}/train`,
  `/api/runs/{id}`), or score an unlabelled dataset with the baseline models (no metrics can be
  computed without outcomes).
"""

_TRUE = {"1", "true", "yes", "on"}


def dataset_routes_enabled(explicit: bool | None = None) -> bool:
    """The legacy dataset upload / training endpoints are off unless explicitly switched on."""
    if explicit is not None:
        return bool(explicit)
    return os.environ.get("CARE_ENABLE_DATASET_ROUTES", "").strip().lower() in _TRUE

TAGS = [
    {"name": "prediction", "description": "Score one patient"},
    {"name": "models", "description": "The five trained models"},
    {"name": "evaluation", "description": "Saved test-set metrics and dashboard chart data"},
    {"name": "datasets", "description": "Upload and validate new datasets"},
    {"name": "runs", "description": "Isolated training and prediction runs on uploaded datasets"},
    {"name": "health", "description": "Service status"},
]


def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a 422 that lists each problem by field name. Submitted values are not echoed back."""
    errors = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p != "body"]
        if loc[:1] == ["patient"] and len(loc) > 1:
            loc = loc[1:]
        msg = err.get("msg", "invalid value")
        if err.get("type") == "extra_forbidden":
            msg = "unexpected field (not one of the approved inputs)"
        elif "input" in err and err["input"] is None and err.get("type") != "missing":
            msg = "must not be null (this input is required for prediction)"
        errors.append({"field": ".".join(loc) or "body", "message": msg, "type": err.get("type", "value_error")})
    missing = sum(e["type"] == "missing" for e in errors)
    detail = f"Invalid prediction request: {len(errors)} problem(s)"
    if missing:
        detail += f", including {missing} missing required field(s)"
    return JSONResponse(status_code=422,
                        content={"detail": detail, "errors": errors, "disclaimer": config.DISCLAIMER})


def _http_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code,
                        content={"detail": exc.detail, "disclaimer": config.DISCLAIMER},
                        headers=getattr(exc, "headers", None))


def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    # Log the details on the server only. Clients never see tracebacks or file paths.
    log.error("unhandled error: %s", type(exc).__name__, exc_info=exc)
    return JSONResponse(status_code=500,
                        content={"detail": "Internal server error", "disclaimer": config.DISCLAIMER})


def create_app(models_dir: Path | None = None, results_dir: Path | None = None, runs_dir: Path | None = None,
               fast_training: bool = False, training_n_jobs: int = -1,
               enable_dataset_routes: bool | None = None) -> FastAPI:
    """`fast_training` (tests only) trains uploaded datasets with one grid point and 2-fold CV.

    `enable_dataset_routes`: mount the legacy dataset upload / training endpoints. None (the default)
    reads CARE_ENABLE_DATASET_ROUTES, which is off unless set to 1/true/yes/on.
    """
    datasets_on = dataset_routes_enabled(enable_dataset_routes)
    models_dir = Path(models_dir or os.environ.get("CARE_MODELS_DIR") or config.MODELS_DIR)
    results_dir = Path(results_dir or os.environ.get("CARE_RESULTS_DIR") or config.RESULTS_DIR)
    runs_dir = Path(runs_dir or os.environ.get("CARE_RUNS_DIR") or config.RUNS_DIR)
    max_upload_bytes = int(float(os.environ.get("CARE_MAX_UPLOAD_MB", "20")) * 1024 * 1024)
    max_rows = int(os.environ.get("CARE_MAX_UPLOAD_ROWS", "100000"))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.model_store = ModelStore(models_dir)
        app.state.results_store = ResultsStore(results_dir)
        app.state.dataset_service = (
            DatasetService(runs_dir, models_dir, max_upload_bytes, max_rows,
                           fast_training=fast_training, n_jobs=training_n_jobs) if datasets_on else None)
        log.info("CARE API ready: %d models loaded; dataset routes %s", len(app.state.model_store.models),
                 "ENABLED" if datasets_on else "disabled")
        try:
            yield
        finally:
            if app.state.dataset_service is not None:
                app.state.dataset_service.shutdown()

    app = FastAPI(
        title="CARE - Clinical Anemia Risk Evaluation API",
        version=__version__,
        description=DESCRIPTION + (DATASETS_DESCRIPTION if datasets_on else ""),
        openapi_tags=TAGS if datasets_on else [t for t in TAGS if t["name"] not in ("datasets", "runs")],
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    origins = [o.strip() for o in os.environ.get(
        "CARE_CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
    app.add_exception_handler(Exception, _unhandled_handler)

    app.include_router(prediction.router)
    app.include_router(models.router)
    app.include_router(metrics.router)
    if datasets_on:
        app.include_router(datasets.router)

    @app.get("/api/health", tags=["health"], summary="Service status")
    def health(request: Request) -> dict:
        store = request.app.state.model_store
        return {"status": "ok", "version": __version__, "models_loaded": sorted(store.models),
                "n_models_loaded": len(store.models), "default_model": store.recommended_key,
                "disclaimer": config.DISCLAIMER}

    return app


app = create_app()
