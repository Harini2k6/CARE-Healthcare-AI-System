"""GET /api/models - the five trained models, their hyperparameters, CV ROC-AUC and thresholds."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["models"])


@router.get(
    "/models",
    summary="List the five trained models",
    description=(
        "Returns, for each model, its name, best hyperparameters, training cross-validation "
        "ROC-AUC (5x5 repeated stratified CV) and stored operating threshold. It also names the "
        "recommended model, which was chosen on training CV only.\n\n"
        "All values come from the saved model metadata."
    ),
)
def list_models(request: Request) -> dict:
    return request.app.state.model_store.model_info()
