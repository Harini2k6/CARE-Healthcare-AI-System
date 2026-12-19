"""POST /api/predict - score one patient with one of the five saved models."""

from __future__ import annotations

from fastapi import APIRouter, Body, Request

from ..input_limits import EXAMPLE_PATIENT
from ..schemas import ErrorResponse, PredictionRequest, PredictionResponse

router = APIRouter(prefix="/api", tags=["prediction"])

_EXAMPLES = {
    "recommended_model": {
        "summary": "Recommended model (default)",
        "description": "A typical patient built from training medians. `model` is left out, so the "
                       "recommended model from the saved model index is used.",
        "value": {"patient": EXAMPLE_PATIENT},
    },
    "random_forest_low_hb": {
        "summary": "Random Forest, low third-trimester Hb",
        "value": {"model": "random_forest",
                  "patient": {**EXAMPLE_PATIENT, "hemoglobin_second_trimester": 10.4,
                              "hemoglobin_third_trimester": 9.8}},
    },
    "not_recorded_values": {
        "summary": "Values not recorded (null is imputed)",
        "value": {"patient": {**EXAMPLE_PATIENT, "AUDIT_result": None, "cervical_cytology_status": None}},
    },
}


@router.post(
    "/predict",
    response_model=PredictionResponse,
    summary="Predict postpartum anemia risk",
    description=(
        "Scores one patient at the Scenario B prediction time: after Consultation 6 (34-36 weeks), "
        "before delivery.\n\n"
        "* **Inputs:** send all **73** inputs, which are the 71 raw features plus the visit 1 and "
        "visit 6 weights. The server derives the 6 engineered features with the Phase 3 "
        "`FeatureBuilder`, giving the 77 model features.\n"
        "* **Model:** `model` picks one of the five saved pipelines. Left out, it defaults to the "
        "recommended model named in the saved model index (see `GET /api/models`, `default_model`).\n"
        "* **Threshold:** the class uses that model's stored operating threshold, which was chosen "
        "on training out-of-fold predictions for recall >= 0.90.\n"
        "* **Missing values:** `null` marks a value as not recorded, and it is imputed. Missing "
        "fields, unknown fields, out-of-range numbers and invalid categories return 422.\n\n"
        "Models are never retrained during a request.\n\n"
        "**Trained on synthetic data - not for clinical use.**"
    ),
    responses={422: {"model": ErrorResponse, "description": "Invalid or incomplete input"}},
)
def predict(request: Request,
            payload: PredictionRequest = Body(..., openapi_examples=_EXAMPLES)) -> PredictionResponse:
    store = request.app.state.model_store
    patient = payload.patient.model_dump()
    return PredictionResponse(**store.predict(payload.model or store.recommended_key, patient))
