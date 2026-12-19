# CARE Frontend — Phase 6 Implementation Report

Date: 2026-12-06. Scope: React/Vite frontend only. No backend, model, preprocessing, training or evaluation file was changed, and no packages were installed.

## 1. Startup commands

You need two terminals.

Backend:

```powershell
cd C:\CARE\backend; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend (development server):

```powershell
cd C:\CARE\frontend; npm run dev
```

Then open http://localhost:5173. Vite proxies `/api/*` and `/openapi.json` to `127.0.0.1:8000`, so the backend must be running.

To make a production build: `cd C:\CARE\frontend; npm run build`. The output goes to `frontend/dist`. The built files still need a server that proxies `/api` to the backend, or `VITE_CARE_API_BASE` set together with the backend's CORS origins.

## 2. Files

**Modified:**
- `vite.config.js`: added an `/openapi.json` proxy.
- `src/api/careApi.js`: API client.
  - Typed errors, AbortSignal support and the `getOpenApi` call.
  - A proxy 5xx with an empty body is now reported as "backend unreachable".
- `src/components/layout/TopNav.jsx`:
  - Responsive, with icon-only items below 420 px.
  - Added a "Predict" item.
  - The status dot and popover show live backend health from `/api/health`.
- `src/components/layout/AppLayout.jsx`: prominent disclaimer banner on every page; horizontal overflow contained.
- `src/pages/DashboardPage.jsx`, `ManualEntryPage.jsx`, `ModelsPage.jsx`, `HistoryPage.jsx`: rewritten and wired to the API.

**New:**
- `src/lib/`
  - `useApi.js`
  - `format.js`
  - `patientSchema.js`: 73 field definitions from OpenAPI, the static section map, and value coercion.
  - `history.js`: localStorage history.
  - `csv.js`: RFC 4180 parse and write.
- `src/components/ui/`: `Card.jsx`, `States.jsx` (loading, error, empty), `Controls.jsx` (threshold toggle, disclaimer banner, badge, stat tile).
- `src/components/charts/`: hand-written SVG and CSS components.
  - `PieChart`
  - `StackedBars`
  - `GroupedBarChart`
  - `RocChart`
  - `ConfusionMatrix`
  - `HBarChart`
  - `MetricsTable`
- `src/components/predict/`: `FieldInput`, `ModelSelect`, `ProbabilityGauge`, `PredictionResult`.
- `src/components/dashboard/`: `CsvBatchCard`, `DashboardSections`.

**Unchanged:**
- Mascot components and assets: `CareMascot`, `MascotController`, `MascotSlot`, `mascotAnimations`, and the GLB.
- `index.html` (Stitch Tailwind config) and `clay.css`.
- Everything under `backend/`.

## 3. Implemented features

### Dashboard (`/`)

**Hero:** the Stitch layout and the 3D mascot stage are kept. The mascot reacts to the CSV workflow:
- `success` when the header is valid;
- `processing` while rows are running;
- `celebration` when every row succeeds;
- `concerned` when rows fail;
- `error` on a bad file.

**CSV upload card:**
- **Header check before anything is sent.** Every one of the 73 inputs must appear exactly once, in any order. The error message lists missing, unexpected and duplicate columns, and says to remove ID and name columns.
- **Cell conversion.** Each cell is converted with the same rules as the manual form. An empty cell means "not recorded", and only where the API allows null. Values outside the OpenAPI min/max limits, wrong categories, and non-0/1 binary values are reported as errors; nothing is clipped or filled in.
- **Processing.** One `POST /api/predict` per row, four at a time.
  - A progress bar shows done/total.
  - Counters show succeeded, failed and predicted anemia.
  - Cancel stops the run.
  - A failed row never stops the run. Each failure is listed with its CSV line number, its stage (validation, backend or network) and the error message.
- **Downloads.**
  - Results CSV: the original cells unchanged, plus `care_model_key`, `care_status`, `care_predicted_class`, `care_predicted_label`, `care_anemia_probability`, `care_operating_threshold`, `care_imputed_inputs`, `care_warnings` and `care_error`.
  - A header-only template.
  - A one-row example file using the API's own example patient.
- **Labelling.** The card states clearly that this is local demonstration processing, not a clinical service.

**Other dashboard cards:**
- Manual prediction card, linking to the form.
- Recommended model card (Logistic Regression): the selection rule, the 1-SE note, all 6 test metrics, the operating threshold, and CV ROC-AUC.

**Model evaluation sections** (everything read from `/api/dashboard`):
- Anemia vs no-anemia pie chart (5,000 patients).
- Train/test stacked distribution.
- Grouped 6-metric comparison of the 5 models plus the dashed clinical rule. It has an operating-threshold vs 0.50 toggle, legend toggles and a full numbers table with the best value per column highlighted.
- Six confusion matrices (5 models plus the rule), with the threshold toggle.
- ROC curves for all 5 models with AUC legend and hover highlight. The rule is shown as a single point, computed from its own saved confusion matrix.
- False-negative analysis:
  - FN counts per model at the operating and 0.50 thresholds;
  - miss rate by delivery type;
  - overlap tiles (missed by all four ML models, missed by any);
  - a full FN detail table.
- Clinical reference rule: the rule text, its confusion matrix, and a rule-vs-Logistic-Regression table (6 metrics, FN and predicted positives).
- "Best on the test set" card, including the backend's note that test results were not used for model selection.

### Prediction (`/manual-entry`, "Predict" in the nav)

- **The form.** All 73 inputs, built from `/openapi.json` and grouped into the 6 sections: Hemoglobin 3, Pre-pregnancy 12, 1st trimester 25, 2nd trimester 12, 3rd trimester 19, Maternal weight 2.
  - 35 number inputs, showing units and the allowed range.
  - 34 Yes/No controls, with "Not recorded" where the API allows null.
  - 4 category dropdowns, with "Not recorded" where allowed.
  - The 3 hemoglobin fields are required.
- **Explicit answers.** An untouched field is an error, not a silent null. "Mark blanks as Not recorded" does this in bulk, visibly. "Load API example patient" fills in the OpenAPI example.
- **Model selector.** All 5 models, showing their thresholds. Logistic Regression is the default and is labelled "Recommended".
- **Validation.** Client-side checks run first. If the backend returns 422, its field errors are mapped back onto the matching fields, and a banner links to the first problem. The sticky sidebar shows progress per section.
- **Result.**
  - Label badge, model name and Recommended badge.
  - Probability gauge with a threshold marker.
  - Threshold and its source, prediction time point, timestamp and target definition.
  - The imputed inputs, by name, and the backend's warnings.
  - The disclaimer, both the UI banner and the backend's own text.
  - The mascot plays `anemia_result` or `no_anemia_result`.
- **History.** Each result is saved to local history as a summary.

### Models (`/models`)

- A 6-metric comparison chart and table (including F2), with the operating vs 0.50 toggle.
- One card per model:
  - the 6 metrics at the selected threshold;
  - test confusion matrix;
  - predicted-class donut, from `n_predicted_positive` / `n`;
  - CV ROC-AUC ± SD, with the scheme, folds and number of candidates;
  - operating threshold, with its rule, target recall, whether the target was met, and its source;
  - training rows and positives, training time and scikit-learn version;
  - a collapsible section with the selected and searched hyperparameters and the out-of-fold training metrics.

### History (`/history`)

- **Storage.** Records are kept in localStorage under the key `care.history.v1`, capped at 500 records. A "Stored only in this browser" notice is shown.
- **What is stored:**
  - Single predictions: id, timestamp, model, predicted class and label, probability, threshold, and the number of imputed inputs.
  - CSV runs: row counts only.
  - No names, IDs or raw clinical inputs.
- **Controls:**
  - Search.
  - Filters: result (anemia, no anemia, CSV runs), model and date.
  - Sort: newest, oldest, highest or lowest probability.
  - Load more.
  - Delete a single record.
  - Delete all, with an inline confirmation.

### Global

- Lavender Clay styling and CARE branding.
- A prominent disclaimer banner on every page: "Trained on synthetic data – not for clinical use."
- The top nav is responsive.
- Loading, error and empty states are consistent across pages. When the backend is unreachable, the error state shows the backend start command and a Retry button.

## 4. Test results

All tests were run against the live backend: 5 models loaded, test set n = 1250.

| Test | Result |
|---|---|
| `npm run build` | Pass (71 modules). Only a size warning for the existing three.js chunk. |
| All 4 pages render | Pass |
| 73-input form | Pass. 73 fields in 6 sections (35 number, 34 Yes/No, 4 dropdown). Submitting the empty form flags 73 fields. The example patient fills 73/73. |
| All 5 models predict from the form | Pass. Logistic Regression is the default and marked Recommended. Each result shows its own probability and threshold. |
| Not recorded / imputation | Pass. With only the 3 hemoglobin values entered and the rest marked not recorded, the backend reports 70 imputed inputs and 1 warning, and both are displayed. |
| CSV header validation | Pass. Missing (2), unexpected (`patient_id`) and duplicate columns are all reported, and nothing is sent. |
| CSV processing | Pass. 6 rows with columns in reversed order: 2 succeeded, 4 failed with row-specific errors (required Hb missing, age 200 out of range, wrong cell count, invalid blood group). The run continued past each failure, and the progress count reached 6/6. |
| CSV download | Pass. The captured CSV holds the original rows plus the care_* columns. The imputed input and warning appear for the row with a blank. |
| History | Pass. 7 records (5 single predictions, 1 earlier form prediction, 1 batch). Result, model, search and date filters, probability sort, delete one and delete all all work. Stored keys contain no raw inputs. |
| Dashboard charts vs API | Pass, checked programmatically against `/api/dashboard`: pie counts, train/test counts, the 30 grouped bars plus 6 rule bars, metrics table, 6 confusion matrices, 5 ROC paths (point counts 2/225/9/246/238 match the API) with their AUCs, FN counts at both thresholds, overlap figures, 18 miss-rate bars, recommended model, and 8 best-on-test items. |
| Models page vs API | Pass. Card metrics at both thresholds, confusion matrices, CV mean ± SD, thresholds and best hyperparameters all match `/api/models` and `/api/metrics`. |
| Responsive layout | Pass. At 375 px (mobile), 768 px (tablet) and 1280 px, the page is never wider than the viewport on any of the 4 pages. Wide tables and charts scroll inside their cards. |
| Backend offline | Pass. Each page shows an error state with the start command, and the nav status dot turns red. Retry recovers once the backend is back. |
| Console | No errors on a clean run of all pages. Remaining warnings: the Tailwind CDN production notice and the React Router v7 future-flag notices. |

## 5. Bugs found and fixed during testing

- **Page wider than the viewport on mobile.** Visually hidden table labels were absolutely positioned and escaped their scroll containers. Fixed by making the scroll wrappers and the layout `relative`.
- **CSV card stuck on "Loading input definitions…".** React StrictMode aborted the first mount, and the shared schema request had been tied to that mount's abort signal. Fixed by fetching the shared schema without a signal.
- **Unhelpful error when the backend is off.** The Vite proxy answers an empty HTTP 500, so the UI showed "Request failed (HTTP 500)". Now the UI says "Cannot reach the CARE backend" and shows the start command.

## 6. Remaining issues and limitations

- **Retry right after a restart.** The first Retry on the prediction page, a few seconds after restarting the backend, failed once; the second Retry succeeded. Not reproduced further.
- **Tailwind from a CDN.** Pages need internet access to style correctly. The CDN also logs a "not for production" warning.
- **`npm audit` findings, carried over.** react-router (high) and esbuild (moderate). Fixing them needs major-version upgrades, which have not been approved.
- **three.js bundle size.** The chunk is about 531 kB. It is size-only, and lazy-loading the mascot would remove the warning.
- **Uneven CSV output for short rows.** A row with the wrong number of cells keeps its original cells, so its line in the results CSV is ragged, but the error is reported.
- **Untested paths.**
  - Cancel was not exercised: the test files finish in under a second.
  - The per-row network-failure path was not run live.
- **CSV vs form for blank values.** In a CSV, an empty cell means "Not recorded". The form, by contrast, requires an explicit choice. Literal text such as `NA` or `null` is rejected rather than interpreted.
