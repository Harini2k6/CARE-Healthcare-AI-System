"""Request and response models for the CARE API (Pydantic v2).

The patient model is generated from the Phase 3 schema (care_ml.schema), so the API can never get
out of step with the 77 approved model features:

* All 73 inputs are required: the 71 raw features plus the two weights that the FeatureBuilder
  uses for weight_gain_to_visit6. The other 5 engineered features are computed by the server and
  are not accepted as input.
* Numeric inputs: finite numbers within app.input_limits.NUMERIC_LIMITS.
* Binary inputs: 0 or 1 (true/false are accepted).
* Categorical inputs: exactly one of the approved levels.
* Unknown fields are rejected (extra="forbid"). This includes patient identifiers, names and any
  postpartum or delivery data.
* null means "not recorded". The saved pipeline imputes it, and the response lists it under
  imputed_inputs. The three hemoglobin values cannot be null.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, create_model

from care_ml import config, schema
from care_ml.model_registry import MODEL_KEYS

from .input_limits import EXAMPLE_PATIENT, NON_NULLABLE, NUMERIC_LIMITS, input_description, input_kind

ModelKey = Literal["dummy", "logistic_regression", "decision_tree", "random_forest", "bagging"]
assert set(ModelKey.__args__) == set(MODEL_KEYS)


def _binary(value: Any) -> Any:
    """Accept 0/1 (int or float) and true/false. Reject everything else, including the strings "0"/"1"."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and value in (0, 1):
        return int(value)
    raise ValueError("must be 0 or 1")


def _patient_field(name: str):
    kind = input_kind(name)
    desc = input_description(name)
    nullable = name not in NON_NULLABLE
    if kind == schema.NUMERIC:
        lo, hi, unit = NUMERIC_LIMITS[name]
        base = Annotated[float, Field(ge=lo, le=hi, allow_inf_nan=False, strict=True)]
        desc = f"{desc}. Allowed range {lo:g}-{hi:g} {unit}."
    elif kind == schema.BINARY:
        base = Annotated[int, BeforeValidator(_binary)]
        desc = f"{desc}. 0 = no, 1 = yes."
    else:
        levels = schema.CATEGORY_LEVELS[name]
        base = Literal[levels]  # type: ignore[valid-type]
        desc = f"{desc}. One of: {', '.join(levels)}."
    if nullable:
        desc += " null = not recorded (imputed)."
        return (Optional[base], Field(..., description=desc, examples=[EXAMPLE_PATIENT[name]]))
    return (base, Field(..., description=desc, examples=[EXAMPLE_PATIENT[name]]))


PatientInput = create_model(  # type: ignore[call-overload]
    "PatientInput",
    __config__=ConfigDict(extra="forbid", json_schema_extra={"example": EXAMPLE_PATIENT}),
    __doc__="Pregnancy data available after Consultation 6 (34-36 weeks), before delivery. "
            "All 73 fields are required; unknown fields are rejected.",
    **{name: _patient_field(name) for name in schema.REQUIRED_INPUT_COLUMNS},
)


class PredictionRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        protected_namespaces=(),
        json_schema_extra={"example": {"patient": EXAMPLE_PATIENT}},
    )

    model: Optional[ModelKey] = Field(
        None,
        description="Which trained model to use. Leave it out (or null) to use the recommended model, which is "
                    "read from the saved model index (GET /api/models -> default_model), never hardcoded.",
    )
    patient: PatientInput  # type: ignore[valid-type]


class PredictionResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_key: ModelKey
    model: str = Field(description="Display name of the model used")
    is_recommended_model: bool
    predicted_class: int = Field(description="1 = predicted postpartum anemia (Hb < 10.0 g/dL), 0 = not predicted")
    predicted_label: str
    anemia_probability: float = Field(description="Model probability of postpartum anemia (0-1)")
    operating_threshold: float = Field(description="Stored threshold. Patients with probability >= threshold are classified 1")
    threshold_source: str
    imputed_inputs: list[str] = Field(description="Inputs sent as null and imputed by the pipeline")
    prediction_timestamp: str = Field(description="UTC time of the prediction, ISO 8601")
    prediction_time_point: str
    target_definition: str
    warnings: list[str]
    disclaimer: str = config.DISCLAIMER


class RunPredictionResponse(PredictionResponse):
    run_id: str = Field(description="The labelled run whose models produced this prediction")


class ErrorItem(BaseModel):
    field: str
    message: str
    type: str


class ErrorResponse(BaseModel):
    detail: str
    errors: list[ErrorItem] = []
    disclaimer: str = config.DISCLAIMER
