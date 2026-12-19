# CARE – Backend Implementation Report (Phase 5: FastAPI)

> **Trained on synthetic data – not for clinical use.**

## 1. Environment

All the packages the API needs were already installed, so nothing was installed for Phase 5:

| Package | Version | Use |
|---|---|---|
| fastapi | 0.111.0 | Web framework, Swagger UI at `/docs` |
| uvicorn | 0.30.1 | ASGI server |
| pydantic | 2.13.4 | Input validation |
| starlette | 0.37.2 | FastAPI dependency |
| httpx | 0.28.1 | Needed only by `fastapi.testclient` in the tests |

**Missing dependencies:** none. matplotlib is still not installed, and it is not needed: the dashboard endpoint returns chart data as JSON for the front end to draw. `backend/requirements.txt` now pins these versions.

## 2. Files created

| File | Purpose |
|---|---|
| `backend/app/__init__.py` | Package marker and API version (0.5.0) |
| `backend/app/main.py` | `create_app()` and `app`. It loads all models and results once at startup and installs CORS and the error handlers. It also serves `/api/health`, Swagger (`/docs`) and ReDoc (`/redoc`). |
| `backend/app/schemas.py` | Pydantic models. `PatientInput` is generated from the Phase 3 schema: 73 required inputs, extra fields forbidden. Also `PredictionRequest`, `PredictionResponse` and `ErrorResponse`. |
| `backend/app/input_limits.py` | Plausibility range for every numeric input, the inputs that may not be null, and a synthetic example patient (training medians and modes) |
| `backend/app/routes/prediction.py` | `POST /api/predict`, with 3 Swagger examples |
| `backend/app/routes/models.py` | `GET /api/models` |
| `backend/app/routes/metrics.py` | `GET /api/metrics` and `GET /api/dashboard` |
| `backend/app/services/prediction_service.py` | `ModelStore`: loads and checks the 5 saved pipelines and builds features with the Phase 3 `FeatureBuilder`. It applies the stored threshold and summarises model metadata. |
| `backend/app/services/metrics_service.py` | `ResultsStore`: reads the saved Phase 4 result JSON files and shapes the metrics and dashboard responses |
| `backend/tests/test_api.py` | 39 unittest tests for the API |
| `documentation/CARE_BACKEND_IMPLEMENTATION_REPORT.md` | This report |

`backend/requirements.txt` was edited to add the pins listed in §1.

Phase 3 and Phase 4 code, the saved models, the results files and the dataset were **not modified**. The tests check that requests leave every file in `models/` and `results/` byte-identical.

## 3. Design

- **Startup:** the five `.joblib` pipelines and the result JSON files are loaded **once**. Models are only ever called with `predict_proba`, and no request retrains anything.
- **Startup checks:** the app refuses to start, rather than serve partial results, if any of these fail:
  - a model or results file is missing;
  - a model's threshold in its metadata differs from `model_index.json`;
  - a model was trained on a different feature list;
  - a model is a fast-mode (smoke-test) model.
- **Inputs and features:** the request carries the **73 raw inputs**: the 71 raw features plus the visit 1 and visit 6 weights. The server runs the Phase 3 `FeatureBuilder` to derive the 6 engineered features, giving the 77 model features. Clients cannot send engineered features.
- **Threshold:** the class is `probability >= operating_threshold`, using the model's own threshold from its saved metadata.
- **Default model:** `logistic_regression`, the recommended model.
- **Artefact location:** the default directories are `backend/models` and `backend/results`. The `CARE_MODELS_DIR` and `CARE_RESULTS_DIR` environment variables override them, and `CARE_CORS_ORIGINS` sets the allowed front-end origins.

### Validation and security

| Rule | Behaviour |
|---|---|
| Field missing from the request | 422, listing every missing field by name |
| Field not in the 73 approved inputs (e.g. `patient_id`, `postpartum_hemoglobin`, engineered features) | 422 `extra_forbidden` |
| Numeric input | Must be a finite JSON number within its plausibility range. Strings, booleans, NaN and Infinity are rejected. The ranges are wider than every value in the dataset, and a test checks this. |
| Binary input | 0/1 or true/false only |
| Categorical input | Exact approved level only. For example `blood_group` must be A, AB, B or O. |
| `null` | Means "not recorded". The pipeline imputes it with the training median or mode, and the response lists it under `imputed_inputs`. It is **not allowed** for the three hemoglobin values. |
| Unknown `model` | 422 |
| Error responses | Report the field and the message, and never echo submitted values |
| Patient identifiers | Never accepted or returned. Per-patient result files are never loaded, and the hash of the training patient ids is removed from the metadata. |
| File system paths | Never returned. A 500 always gives the generic "Internal server error". |
| Saved models | Opened read-only. Note that joblib files should only ever be loaded if CARE itself produced them. |

## 4. API endpoints

| Method | Path | Returns |
|---|---|---|
| POST | `/api/predict` | Predicted class, anemia probability, the model used, the operating threshold, imputed inputs, warnings, a UTC timestamp and the disclaimer |
| GET | `/api/models` | The 5 models with their best hyperparameters, grids, CV ROC-AUC (mean/SD over 25 folds) and operating thresholds and how they were chosen. Also the recommended and default model. |
| GET | `/api/metrics` | For each model, accuracy, precision, recall, F1, F2, ROC-AUC and the confusion matrix, at **both** the operating threshold and 0.50, plus the Hb T3 < 11 reference rule. Read from `results/metrics.json`. |
| GET | `/api/dashboard` | Data for these charts: <ul><li>total patients</li><li>the anemia class-distribution **pie chart**</li><li>the train/test distribution</li><li>the 5-model comparison</li><li>confusion matrices</li><li>ROC curves</li><li>false-negative analysis</li></ul>It also returns the recommended model, best-on-test (marked as not used for selection) and the reference rule. |
| GET | `/api/health` | Status and the models loaded |
| GET | `/docs`, `/redoc`, `/openapi.json` | Swagger UI, ReDoc and the OpenAPI schema with descriptions and examples |

## 5. Sample prediction response

Request: the Swagger example patient with Hb T2 set to 10.4 and Hb T3 to 9.8, using the default model. This is real output from `uvicorn`:

```json
{
  "model_key": "logistic_regression",
  "model": "Logistic Regression",
  "is_recommended_model": true,
  "predicted_class": 1,
  "predicted_label": "Elevated risk of postpartum anemia",
  "anemia_probability": 0.957189159539064,
  "operating_threshold": 0.5295902231849632,
  "threshold_source": "out-of-fold predictions on the training split only",
  "imputed_inputs": [],
  "prediction_timestamp": "2026-12-05T15:56:48+00:00",
  "prediction_time_point": "Scenario B: after Consultation 6 (34-36 weeks), before delivery",
  "target_definition": "Postpartum anemia = postpartum hemoglobin < 10.0 g/dL",
  "warnings": [],
  "disclaimer": "Trained on synthetic data - not for clinical use."
}
```

Example validation error (422):

```json
{
  "detail": "Invalid prediction request: 2 problem(s), including 1 missing required field(s)",
  "errors": [
    {"field": "bmi", "message": "Field required", "type": "missing"},
    {"field": "patient_id", "message": "unexpected field (not one of the approved inputs)", "type": "extra_forbidden"}
  ],
  "disclaimer": "Trained on synthetic data - not for clinical use."
}
```

## 6. Test results

```
python -m unittest discover -s tests -t .
Ran 109 tests in ~40s
OK
```

The suite is 51 Phase 3 tests, 19 Phase 4 tests and **39 Phase 5 API tests**. It passed on three consecutive runs. One earlier run reported a one-off import error in `test_api` that did not happen again.

The API tests cover:

- **Startup:** the API starts and `/api/health` responds.
- **Models:** all five load with the expected classifier types.
- **Docs:** Swagger and OpenAPI are served, with 73 required inputs and extra fields forbidden.
- **Startup refusal:** the app refuses to start without models or with a threshold mismatch.
- **Predictions:** valid predictions work with the default model and with each of the five models.
- **Thresholds:** they equal the saved metadata and `model_index.json`, and the class equals `p >= threshold`.
- **End to end:** raw dataset values for 10 test patients go through the API (FeatureBuilder, then the pipeline). The probabilities match the saved Phase 4 `test_predictions.csv` to 1e-10 for all five models.
- **Missing inputs:** a single missing field, all 73 missing, no patient object, an empty body and malformed JSON all give 422. Nullable inputs are imputed and reported, and null hemoglobin is rejected.
- **Invalid inputs:**
  - out-of-range numbers, wrong types and NaN;
  - invalid categories, including case and "missing";
  - invalid binary values;
  - unexpected fields (`patient_id`, postpartum data, engineered features, `threshold`);
  - unknown model names;
  - no submitted values in the errors.
- **Results endpoints:** `/api/models`, `/api/metrics` and `/api/dashboard` match the saved metadata, `metrics.json`, `metrics.csv`, `false_negative_analysis.json` and `confusion_matrices.json`.
- **Dashboard data:** the pie-chart counts match `train.csv` and `test.csv` (989 anemic of 5000), and every chart contains all five models.
- **No retraining:**
  - `fit` is patched to raise on every estimator and pipeline class, and every request still succeeds;
  - the model and result files are byte-identical after requests;
  - the Logistic Regression coefficients in memory are unchanged.
- **No leaks:** no response contains a file path, patient id, id hash or `.joblib` name, and internal errors return a generic 500.
- **Input limits:** every dataset value falls within the input ranges.

## 7. Startup commands

```powershell
cd C:\CARE\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000/docs.

The models must exist first. If needed, regenerate them with `python -m care_ml.train` followed by `python -m care_ml.evaluate`. Startup takes about 8 s, mostly the scikit-learn and pandas imports.

```powershell
cd C:\CARE\backend
python -m unittest discover -s tests -t . -v
```

## 8. Notes and limitations

- **Numeric ranges:** these are typo and unit guards, not clinical reference ranges. Adjust them in `app/input_limits.py` if real-world data is used.
- **Dummy predictions:** they carry a warning that this model is a chance-level baseline.
- **No authentication:** the API has no authentication or rate limiting, which suits a local demo. Add both before any shared deployment.
- **Synthetic data:** all results come from a model trained on synthetic data and are not for clinical use.
