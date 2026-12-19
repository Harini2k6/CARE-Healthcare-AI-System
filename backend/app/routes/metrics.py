"""GET /api/metrics and GET /api/dashboard - saved evaluation results (never recomputed or hardcoded)."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["evaluation"])


@router.get(
    "/metrics",
    summary="Test-set evaluation metrics for all five models",
    description=(
        "For each model this returns accuracy, precision, recall, F1, F2, ROC-AUC and the "
        "confusion matrix (TN, FP, FN, TP). Each is given at the model's **operating threshold** "
        "and at the **default 0.50 threshold**. The Hb T3 < 11.0 g/dL clinical reference rule is "
        "included for comparison.\n\n"
        "The values are read from `results/metrics.json`."
    ),
)
def get_metrics(request: Request) -> dict:
    return request.app.state.results_store.metrics()


@router.get(
    "/dashboard",
    summary="Chart data for the dashboard",
    description=(
        "Returns JSON data for the front end to draw these charts:\n\n"
        "* the anemia class-distribution **pie chart**;\n"
        "* the train/test distribution;\n"
        "* the five-model comparison;\n"
        "* confusion matrices;\n"
        "* ROC curves;\n"
        "* the false-negative analysis.\n\n"
        "It also returns the recommended model and the clinical reference rule. No images are "
        "rendered on the server."
    ),
)
def get_dashboard(request: Request) -> dict:
    return request.app.state.results_store.dashboard()
