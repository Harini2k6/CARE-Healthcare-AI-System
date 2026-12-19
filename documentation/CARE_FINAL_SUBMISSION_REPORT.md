# CARE — Final Submission Report

**CARE: Clinical Anemia Risk Evaluation.** Prediction of postpartum anemia from antenatal data.

Audit date: 2026-12-06. Audited by running the project end to end. Every test result below is real output from this audit, unless it is marked *not performed*.

> **Trained on synthetic data – not for clinical use.**
>
> CARE is an academic demonstration. It was trained and evaluated only on a synthetic dataset and has no clinical validity. It must not be used for diagnosis, screening or treatment decisions.

---

## 1. Project overview

CARE predicts whether a pregnant patient will develop **postpartum anemia**, defined as postpartum hemoglobin < 10.0 g/dL.

**Prediction time point (Scenario B):** after Consultation 6 (34–36 weeks), before delivery. No delivery or postpartum information is ever used as an input.

**Deliverables:**
- **Machine learning pipeline:** five scikit-learn algorithms, trained with cross-validation on the training split only, evaluated once on a held-out test split. A simple clinical rule (Hb T3 < 11.0 g/dL) is included for comparison.
- **FastAPI backend:** serves predictions and the saved evaluation results.
- **React web app:** a dashboard with charts, a 73-input prediction form, CSV batch prediction, a model comparison page and browser-local history. It includes an animated 3D Blender mascot.

## 2. Final architecture

```
Synthetic dataset (.xlsx, 5,000 patients)
   │  care_ml.prepare   load → validate → target → 77 features → leakage check → stratified split
   ▼
backend/data/processed  (train 3,750 / test 1,250)
   │  care_ml.train     5 pipelines (preprocessing + model), 5×5 repeated stratified CV, grid search,
   │                    operating threshold from out-of-fold training predictions (recall ≥ 0.90)
   ▼
backend/models/*.joblib + metadata
   │  care_ml.evaluate  single evaluation on the held-out test set
   ▼
backend/results/*.json|csv
   │
   ▼
FastAPI (backend/app)  ── /api/predict, /api/models, /api/metrics, /api/dashboard, /api/health, /openapi.json
   │  (Vite dev proxy: /api, /openapi.json → 127.0.0.1:8000)
   ▼
React + Vite frontend (frontend/)  ── Dashboard · Predict · Models · History, SVG charts, three.js mascot
```

**Technology stack:**
- Python 3.13.7 with scikit-learn 1.9.1, pandas 3.1.0, numpy 2.5.4, FastAPI 0.111.0, uvicorn 0.30.1 and pydantic 2.13.4.
- Node 24.16 / npm 11.13 with React 18.3, react-router 6.30, Vite 5.4 and three.js 0.169.
- Tailwind is loaded from a CDN.
- There is no chart library; every chart is hand-written SVG.

## 3. The five ML algorithms

All five run on the same 77 features with the same preprocessing. The only difference is that feature scaling is used for Logistic Regression only.

Hyperparameters were selected by grid search, scored by mean ROC-AUC over a repeated stratified 5×5 CV (25 folds, seed 42), on the training split only. All values below come from `backend/results/training_summary.json`.

| # | Algorithm | Role | Selected hyperparameters | Candidates | CV ROC-AUC (mean ± SD) |
|---|---|---|---|---|---|
| 1 | Dummy Classifier | Baseline (class prior) | `strategy=prior` | 1 | 0.500 ± 0.000 |
| 2 | **Logistic Regression** | Linear probabilistic model (**recommended**) | `C=0.01, class_weight=balanced, l1_ratio=1.0` | 20 | **0.9141 ± 0.0115** |
| 3 | Decision Tree | Interpretable tree | `class_weight=balanced, max_depth=3, min_samples_leaf=50` | 30 | 0.9063 ± 0.0125 |
| 4 | Random Forest | Tree ensemble | `class_weight=None, max_depth=10, min_samples_leaf=20` | 12 | 0.9098 ± 0.0124 |
| 5 | Bagging Classifier | Bootstrap aggregating | `estimator__max_depth=8, max_features=0.5, max_samples=1.0` | 8 | 0.9055 ± 0.0128 |

**Model selection:**
- The highest mean CV ROC-AUC wins. Models within one standard error of it are treated as equivalent.
- Tie-break: the highest out-of-fold F2 at the operating threshold, then simplicity.
- Result: **Logistic Regression**. The test set was never used to choose the model.

**Operating threshold:** for each model, the highest threshold that still reaches out-of-fold training recall ≥ 0.90. Every model met this target.

## 4. Dataset and preprocessing summary

**Source:** `dataset/Complete Pregnant patients - Synthetic Dataset.xlsx` (sheet `dataset_en`) and `Dictionary.csv`.
- 5,000 synthetic patients, all with unique IDs and no duplicate rows.
- The file was never modified. Its SHA-256 is `d77fc4e3…f3edad9`, re-checked in this audit (see §8).

**Target:** `postpartum_hemoglobin < 10.0` g/dL. 989 patients are anemic (19.78%). Both target columns are removed from the inputs.

**Features:** 77 model features.
- **71 raw columns** available up to Consultation 6.
- **6 engineered features:**
  - Hb trend;
  - minimum antenatal Hb;
  - weight gain to visit 6;
  - pre-eclampsia, gestational hypertension and fetal growth restriction, each recalculated from pre-delivery data.
- **91 columns excluded**, each with a recorded reason (delivery or postpartum data, leakage, identifiers).

**API inputs:** 73. The 6 engineered features are computed from them inside the pipeline. The three hemoglobin values are required. Every other input may be sent as `null` ("not recorded") and is then imputed.

**Preprocessing:** a `ColumnTransformer` fitted only inside training folds. It produces 89 output columns.

| Feature type | Count | Preprocessing |
|---|---|---|
| Numeric | 36 | Median imputation, then standard scaling (Logistic Regression only) |
| Binary | 37 | Most-frequent imputation |
| Categorical | 4 | "missing" category, then one-hot encoding with fixed levels |

**Split:** stratified 75/25 by `patient_id`, seed 42.
- Train: 3,750 patients (742 anemic).
- Test: 1,250 patients (247 anemic).
- Re-running the split reproduces it exactly, which is covered by a test.

Leakage tests confirm that no excluded or postpartum column influences the features. Details are in [PREPROCESSING_REPORT.md](PREPROCESSING_REPORT.md), [FEATURE_SCHEMA.md](FEATURE_SCHEMA.md) and [CARE_DATASET_ANALYSIS.md](CARE_DATASET_ANALYSIS.md).

## 5. Model evaluation results

All results are on the held-out test set (n = 1,250, 247 anemic), copied from `backend/results/metrics.json`. This audit confirmed that `/api/metrics` and `/api/dashboard` serve exactly these values.

### At each model's operating threshold (the threshold used for predictions)

| Model | Threshold | Accuracy | Precision | Recall | F1 | F2 | ROC-AUC | TN / FP / FN / TP |
|---|---|---|---|---|---|---|---|---|
| Dummy Classifier | 0.198 | 0.198 | 0.198 | 1.000 | 0.330 | 0.552 | 0.500 | 0 / 1003 / 0 / 247 |
| **Logistic Regression** | 0.530 | 0.799 | 0.495 | 0.887 | **0.636** | **0.766** | **0.919** | 780 / 223 / 28 / 219 |
| Decision Tree | 0.509 | 0.770 | 0.459 | **0.919** | 0.612 | 0.765 | 0.909 | 735 / 268 / 20 / 227 |
| Random Forest | 0.165 | 0.782 | 0.472 | 0.887 | 0.616 | 0.754 | 0.907 | 758 / 245 / 28 / 219 |
| Bagging Classifier | 0.178 | 0.786 | 0.477 | 0.891 | 0.621 | 0.759 | 0.906 | 762 / 241 / 27 / 220 |
| *Clinical rule: Hb T3 < 11.0 (reference)* | — | 0.854 | 0.596 | 0.802 | 0.684 | 0.750 | 0.834† | 869 / 134 / 49 / 198 |

† For the rule, ROC-AUC is computed from its yes/no decision as (sensitivity + specificity) / 2.

The Dummy Classifier's 1.000 recall comes from labelling every patient anemic; it is a baseline, not a usable model.

### At the default 0.50 threshold

| Model | Accuracy | Precision | Recall | F1 | F2 | ROC-AUC | TN / FP / FN / TP |
|---|---|---|---|---|---|---|---|
| Dummy Classifier | 0.802 | 0.000 | 0.000 | 0.000 | 0.000 | 0.500 | 1003 / 0 / 247 / 0 |
| Logistic Regression | 0.778 | 0.468 | 0.915 | 0.619 | 0.768 | 0.919 | 746 / 257 / 21 / 226 |
| Decision Tree | 0.770 | 0.459 | 0.919 | 0.612 | 0.765 | 0.909 | 735 / 268 / 20 / 227 |
| Random Forest | 0.870 | 0.711 | 0.579 | 0.638 | 0.601 | 0.907 | 945 / 58 / 104 / 143 |
| Bagging Classifier | 0.855 | 0.667 | 0.534 | 0.593 | 0.556 | 0.906 | 937 / 66 / 115 / 132 |

**Interpretation:**
- Logistic Regression has the highest test ROC-AUC (0.919), F1 (0.636) and F2 (0.766) at the operating thresholds.
- All four real models miss far fewer anemic patients than the Hb T3 < 11 rule: 20–28 missed, against 49 for the rule.
- Most missed patients have postpartum Hb just below the cut-off (median 9.8 g/dL).
- These numbers describe performance on synthetic data only. They say nothing about clinical performance.

Full analysis: [CARE_MODEL_TRAINING_REPORT.md](CARE_MODEL_TRAINING_REPORT.md) and [CARE_MODEL_EVALUATION_REPORT.md](CARE_MODEL_EVALUATION_REPORT.md).

## 6. Backend API summary

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/predict` | Body `{ "model"?: <one of 5>, "patient": { 73 inputs } }`. Returns the predicted class and label, anemia probability, operating threshold, imputed inputs, warnings, timestamp and disclaimer. Default model: `logistic_regression`. |
| GET | `/api/models` | The 5 models: hyperparameters and search grid, CV ROC-AUC, thresholds and the selection rule. |
| GET | `/api/metrics` | Saved test metrics at the operating and 0.50 thresholds, plus the clinical rule. |
| GET | `/api/dashboard` | Chart data: class and split distributions, model comparison, confusion matrices, ROC curves and false-negative analysis. |
| GET | `/api/health` | Status, version, loaded models and disclaimer. |
| GET | `/openapi.json`, `/docs` | Schema with all 73 inputs (types, ranges, categories, examples), and Swagger UI. |

**Input validation (`additionalProperties: false`):** invalid input returns HTTP 422 with an error for each field. This covers missing fields, unknown fields, out-of-range values, wrong categories, null hemoglobin and unknown model names.

**CORS:** only `localhost:3000` and `localhost:5173` are allowed.

## 7. Frontend features

**Dashboard:**
- The 3D mascot stage. The mascot reacts to the CSV workflow.
- CSV batch upload:
  - Headers are checked before anything is sent.
  - Each row is sent as its own `/api/predict` call.
  - Progress and cancel, with errors listed per row.
  - The results CSV contains the original rows unchanged plus the results. A template and an example file are offered.
  - The card states clearly that this is local demonstration processing, not a clinical service.
- The recommended-model card, and a link to the manual prediction form.
- Charts, all read from `/api/dashboard`:
  - anemia vs no-anemia pie chart;
  - train/test distribution;
  - the 5 models × 6 metrics comparison, with a threshold toggle and a numbers table;
  - confusion matrices;
  - ROC curves, with the clinical rule shown as a point;
  - false-negative analysis;
  - clinical-rule comparison;
  - "best on the test set" notes.

**Predict:**
- All 73 inputs, built from `/openapi.json` and arranged in 6 sections, with Yes/No, dropdown and "Not recorded" controls.
- Client-side validation, plus server 422 errors mapped back to the matching fields.
- A model selector for all 5 models, with Logistic Regression as the default, marked Recommended.
- The result shows the probability on a gauge with the threshold, the model, imputed inputs, warnings, timestamp and disclaimer. The mascot plays the matching result animation.

**Models:**
- All 5 models with all 6 metrics, including F2, at the operating and 0.50 thresholds.
- For each model: confusion matrix, predicted-class split, CV ROC-AUC ± SD, threshold rule, and hyperparameters (selected and searched).

**History:**
- Browser-local only (localStorage). Only summaries are stored: no names, IDs or clinical inputs.
- Search, filters, sort, delete one record, and delete all with confirmation.

**Global:**
- Lavender Clay design and CARE branding.
- A disclaimer banner on every page.
- Responsive navigation and layouts.
- Consistent loading, empty and error states. When the backend is unreachable, the error state shows how to start it.

## 8. Testing results (this audit)

### Passed

| # | Check | Result |
|---|---|---|
| 1 | Folder structure | **Pass.** `backend/` (app, care_ml, data/processed, models, results, tests), `dataset/`, `documentation/`, `frontend/` (src, public/assets/mascot) and `reference_projects/` are all present (§11). |
| 2 | Backend test suite | **Pass: `Ran 109 tests … OK`** (35 s, exit code 0). The suite includes a fast training run that writes only to a temporary folder. Saved artefacts were confirmed untouched afterwards. |
| 3 | Frontend production build | **Pass.** `vite build`: 71 modules, built in 3.0 s. One warning: the three.js chunk is 531 kB. |
| 4 | Start backend and frontend | **Pass.** `/api/health` reports status ok, version 0.5.0, 5 models loaded. The Vite dev server responds with HTTP 200 on :5173. |
| 5 | API endpoints | **Pass.** `/api/health`, `/api/models`, `/api/metrics`, `/api/dashboard`, `/openapi.json` (73 inputs) and `/docs` all return 200. `/api/predict` returns 200 for each of the 5 models and uses `logistic_regression` when no model is given. All 5 invalid-input cases return 422 with field errors. |
| 6 | Manual prediction, all 5 models | **Pass.** Example patient through the UI: Dummy 19.8% (threshold 19.8%, anemia); LR 34.0% (53.0%); DT 25.9% (50.9%); RF 1.9% (16.5%); Bagging 2.5% (17.8%). These are identical to direct API calls. The result card shows the timestamp, imputed inputs, warnings and disclaimer. LR is the default and marked Recommended. |
| 7 | CSV upload, valid and invalid | **Pass.** A file with a `patient_name` column and a missing Hb column was rejected before anything was sent. A 6-row file gave 3 succeeded and 3 failed, each failure with its own message: Hb "abc" not a number, tobacco_use = 2, bmi = 5 out of range. Progress reached 6/6. A blank optional cell was sent as "not recorded". |
| 8 | CSV results download | **Pass.** The first 73 header columns are the inputs, followed by the 9 `care_*` result columns. All original cells are byte-identical to the upload, and each row has its own status. |
| 9 | Dashboard charts vs backend | **Pass.** Checked programmatically against `/api/dashboard`. Pie counts, train/test counts, the 36 bars and their values, the metrics table at both thresholds, 6 confusion matrices at both thresholds, and 5 ROC curves (point counts and AUCs) all match. FN counts at both thresholds, overlap tiles, 18 miss-rate bars and the clinical rule table also match. The API values were also confirmed equal to `backend/results/*.json`. |
| 10 | All 5 models × 6 metrics | **Pass.** Each model card on the Models page shows Accuracy, Precision, Recall, F1-score, F2-score and ROC-AUC. They equal `/api/metrics` at both thresholds. |
| 11 | Confusion matrices and ROC curves | **Pass** on both the Dashboard and the Models page (see 9 and 10). The clinical rule appears as a single ROC point. |
| 12 | Browser-local history and deletion | **Pass.** 6 records: 5 predictions and 1 CSV batch. Stored keys hold no raw inputs or identifiers. The result filter, delete one (6 → 5) and delete all (→ 0, back to the empty state) work. The "Stored only in this browser" notice is shown. |
| 13 | 3D Blender mascot | **Pass.** It renders on the Dashboard stage (wave, then idle), in the prediction result (`no_anemia_result` clip), and in the History empty state (`sleeping`). The header slots show the mascot preview image. |
| 14 | Responsive layouts | **Pass** at 375 px, 768 px and 1280 px on all 4 pages: the page is never wider than the viewport, and the 4-item nav fits. Unknown routes redirect to `/`. |
| 15 | Disclaimer | **Pass (UI).** The exact text "Trained on synthetic data – not for clinical use." is shown in a banner on every page and in every prediction result. **Docs:** see the limitations in §9. |
| 16 | Hardcoded metrics, fake data, placeholders, TODOs, links | **Pass.** No metric values are hardcoded in `frontend/src`. The only fixed numbers are styling, axis ticks and the approved descriptive constants (73 inputs, recall ≥ 0.90 rule). No TODO or FIXME markers anywhere in the code or docs. No fabricated records. No broken relative links in `documentation/`. All UI links work. |
| 17 | Artefact integrity | **Pass.** The dataset SHA-256 still equals the recorded value. Models were last written 2026-12-05 21:04–21:09, results 21:09–21:11 and processed data 20:41 (Phases 3–4). Nothing changed after the test run. |
| 18 | Startup instructions | **Pass.** The documented commands match the environment and `package.json`. The one omission is noted in §10: on a fresh machine, `npm install` must run first. |
| — | Browser console | No errors on a clean load of every page. Warnings remain for the Tailwind CDN and React Router v7 future flags. |

### Not performed or only partly covered

| Check | Status |
|---|---|
| Cancelling a CSV run | **Not performed.** Test files finish in under 1 s, so there was no time to press Cancel. |
| Network failure partway through a CSV run | **Not performed live.** The code path exists, but the backend was not killed during a batch. |
| Serving the production build | **Not performed.** `npm run build` succeeds, but the `dist/` output was not served and tested. The demonstration uses the dev server. |
| Real browsers other than the built-in Chromium pane | **Not performed** (Firefox, Safari, physical phones). Mobile and tablet were emulated by viewport size. |
| Clean-machine installation | **Not performed.** `pip install -r backend/requirements.txt` and `npm install` were not repeated on a fresh machine. |
| Clinical validity | **Not applicable.** Synthetic data only; CARE makes no clinical claim. |

## 9. Known limitations

**Data and use:**
- **Synthetic data only.** Every metric describes synthetic patients. CARE has no clinical validity and is not for clinical use.
- **Small subgroups.** The test set has 247 positives, so metrics for small subgroups, such as miss rate by delivery type, are uncertain.

**Frontend dependencies and build:**
- **Tailwind CSS loads from a CDN.** The UI needs internet access to look right, and the CDN logs a "not for production" warning.
- **`npm audit` reports** react-router (high) and esbuild (moderate). Fixing them requires major-version upgrades, which were not done.
- **The three.js bundle is 531 kB.** This causes only a build size warning.

**Interface:**
- **Mascot placement on desktop.** The stage stretches to match the taller right column, so at 1280×900 the mascot sits partly below the first screen. This is cosmetic.
- **Leftover Stitch text.** Some wording from the original design export remains: "Reserved viewport for Blender 3D character states…" under the mascot, and a static "Clinical Researcher" profile popover. Neither shows any data.
- **CSV blank values.** An empty cell means "not recorded", while text such as `NA` or `null` is rejected. A row with the wrong number of cells keeps its original cells, so its line in the results CSV is ragged.
- **Retry after a restart.** In earlier testing, the first Retry click right after restarting the backend failed once and the second succeeded. Not reproduced in this audit.

**Documentation:**
- **Disclaimer wording.**
  - The backend returns the disclaimer with a hyphen ("synthetic data - not for clinical use"); the UI uses the en dash.
  - Four reports contain the exact en-dash sentence.
  - `CARE_DATASET_ANALYSIS.md`, `FEATURE_VALIDATION_REPORT.md` and `PREPROCESSING_REPORT.md` use their own wording.
  - `CARE_REPOSITORY_ANALYSIS.md` and the generated `FEATURE_SCHEMA.md` contain no disclaimer.
- **Earlier test counts.** Older phase reports quote the test counts of their own phase (for example 51 tests in Phase 3). The current total is 109.

**Deployment:**
- **Local only.** There is no authentication and no deployment configuration. History lives only in the browser.

## 10. Exact startup commands (Windows PowerShell)

**First time on a new machine only:**

```powershell
cd C:\CARE\backend; pip install -r requirements.txt
```

```powershell
cd C:\CARE\frontend; npm install
```

**Terminal 1 — backend** (wait for "Application startup complete"):

```powershell
cd C:\CARE\backend; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — frontend:**

```powershell
cd C:\CARE\frontend; npm run dev
```

Open **http://localhost:5173**. The API docs are at http://127.0.0.1:8000/docs.

**Optional checks:**

```powershell
cd C:\CARE\backend; python -m unittest discover -s tests -t .
```

```powershell
cd C:\CARE\frontend; npm run build
```

**Do not run during a demonstration:** `python -m care_ml.train` and `python -m care_ml.evaluate` rebuild the saved models and results; training takes about 6 minutes. They are not needed, because the trained artefacts are already in `backend/models` and `backend/results`.

## 11. Project folder structure

```
C:\CARE
├── backend
│   ├── app                 FastAPI app: main.py, schemas.py, input_limits.py, routes/, services/
│   ├── care_ml             ML pipeline: schema, data, features, preprocessing, splitting, prepare, train, evaluate, xlsx_reader
│   ├── data/processed      train.csv, test.csv, split_assignments.csv, feature_schema.json, preprocessing_metadata.json
│   ├── models              5 × .joblib + metadata, model_index.json, feature_schema.json
│   ├── results             metrics, ROC curves, confusion matrices, FN analysis, predictions, training summary
│   ├── tests               109 unittest tests (schema, data, features, leakage, preprocessing, split, models, API)
│   └── requirements.txt
├── dataset                 Complete Pregnant patients - Synthetic Dataset.xlsx, Dictionary.csv (unmodified)
├── documentation           phase reports, this report, design/stitch_export (original UI design)
├── frontend
│   ├── public/assets/mascot  CARE_Mascot_Test.glb (11 clips), preview PNG, animation_manifest.json
│   ├── src
│   │   ├── api             careApi.js
│   │   ├── components      charts/, dashboard/, layout/, mascot/, predict/, ui/
│   │   ├── lib             format, useApi, patientSchema, history, csv
│   │   ├── pages           Dashboard, ManualEntry (Predict), Models, History
│   │   └── styles          clay.css, design system notes
│   ├── index.html, package.json, vite.config.js
└── reference_projects      two external projects analysed in Phase 1 (not part of CARE)
```

## 12. Final submission checklist

- [x] The dataset is unmodified (SHA-256 verified).
- [x] Five ML algorithms trained, with saved models and metadata.
- [x] Model selected on training cross-validation only; the test set was used once, for evaluation.
- [x] All six metrics (Accuracy, Precision, Recall, F1, F2, ROC-AUC) at the operating and 0.50 thresholds, plus the clinical reference rule.
- [x] All 109 backend tests pass.
- [x] All API endpoints work, and invalid input is rejected with field-level errors.
- [x] Frontend production build succeeds.
- [x] Manual prediction works with all 5 models.
- [x] CSV upload with validation, per-row errors and download.
- [x] Every dashboard chart matches the backend data.
- [x] Confusion matrices and ROC curves for all 5 models.
- [x] Browser-local history with deletion; no identifiers stored.
- [x] The 3D Blender mascot renders and animates.
- [x] Responsive at mobile, tablet and desktop sizes.
- [x] Disclaimer on every UI page and in every prediction.
- [x] No hardcoded metrics, fake data, TODOs or broken links.
- [x] Startup instructions verified.
- [ ] *Optional:* add the exact disclaimer sentence to the two docs that lack one and align the wording of three others (§9).
- [ ] *Optional, not tested:* CSV cancel, a network drop mid-batch, serving the production build, other browsers, a clean-machine install (§8).
