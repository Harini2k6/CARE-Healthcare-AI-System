# CARE – Final End-to-End Audit Report

**Project:** CARE (Clinical Anemia Risk Evaluation), which predicts postpartum anemia (postpartum Hb < 10.0 g/dL) after Consultation 6
**Audit date:** 2026-12-08
**Scope:**
- Frontend: React + Vite, Stitch template, Blender GLB mascot.
- Backend: FastAPI.
- ML integration: 5 saved models.
- Also covered: mascot animation, responsive layout, performance, security and data handling.

**Method:** Every result marked PASS/FAIL below was actually executed against running servers:
- **Backend:** uvicorn on `127.0.0.1:8010` with info logging.
- **Frontend:** the Vite dev server (port 5174) and the production build served by `vite preview` (port 4174), both pointed at that backend.
- **Browser:** the browser tests ran in the built-in Chromium browser pane.
- **API tests:** a Python stdlib script (`urllib`).

Items that were only checked by reading code are labelled **"inspected – not executed"** and are not counted as tests.

> Disclaimer preserved throughout the app and API: *"Trained on synthetic data – not for clinical use."*

---

## A. Executive Summary

| Item | Result |
|---|---|
| Total tests executed | **95** (47 API / ML tests + 48 browser / system tests) |
| Passed | **92** |
| Failed | **3** (UI-05, UI-33, UI-40; see section H) |
| Critical bugs | **0** |
| High | **1** (BUG-01: the page depends on CDNs; it is unstyled offline) |
| Medium | **4** |
| Low | **5** |
| Code changes made during the audit | **None.** No critical bug was found, so no source, model or backend file was modified. |
| Anemia animation (`anemia_result`) | **Works.** It played for 4535 ms after a class-1 response, then returned to idle. |
| No-anemia animation (`no_anemia_result`) | **Works.** It played for 4040 ms after a class-0 response, then returned to idle. |
| Verdict | **Ready after minor fixes.** See section K. |

**Core functionality works end to end:**
- 11-field form → 73-key API request → saved model → Dashboard result → matching mascot clip → History entry.
- Both prediction outcomes were produced by the real backend with controlled inputs. No prediction was manipulated.
- Predictions from the live API reproduce the saved held-out test predictions exactly: 150 calls, maximum difference 2.78e-17.

**The main demonstration risk is BUG-01.** The styling (Tailwind runtime), fonts and icons come from internet CDNs. On a venue network without internet access, the app renders unstyled.

---

## B. Frontend

### B.1 Pages tested
| Page | What was tested | Result |
|---|---|---|
| Dashboard (`/`) | State before a prediction; state after a prediction; two-column layout; auto-scroll; best-model card; metrics; persistence after refresh; backend down | PASS |
| Manual Entry (`/manual-entry`) | Cases A–F; validation; focus management; model selector; request payload; failure handling | PASS, except UI-05 (the out-of-range message is wrong) |
| Models (`/models`) | 5 model cards; 60 doughnut values (operating threshold and the default 0.50 view) checked against the API; "Detailed analysis" section | PASS |
| History (`/history`) | Records; local time; filters; delete one; delete all (with confirmation); empty state; no clinical data | PASS |
| Navigation | All nav links, the logo, Back to Dashboard, New prediction, Enter Patient Data, browser back/forward, unknown route → `/`, active-link marking, Notifications and Clinician popovers | PASS |

### B.2 Dashboard layout (final layout requested by the user)
The layout was verified by measuring element positions at 1280 px after a prediction.

**Before a prediction:**
- Left column: the mascot and the welcome text.
- Right column: only the "Enter Data Manually" card.
- No Prediction Result, Best-Performing Model or Performance Metrics card exists in the DOM.

**After a prediction:**
- Enter card at (x 438, y 158).
- Prediction Result directly below it in the same right column, at (438, 350).
- Best-Performing Model at (24, 784), full width below both columns, followed by Performance Metrics.

**On narrow screens:**
- Below 768 px the columns stack.
- From 768 px up there are two columns.

### B.3 Manual Entry cases (all run in the browser)
| Case | Inputs | Requests sent | Outcome |
|---|---|---|---|
| A | All 11 fields (Test B values) | 1 request: 73 keys, 62 null | 200. NO ANEMIA DETECTED, 3.0% (LR) |
| B | Only the 3 Hb fields; Random Forest selected | 1 request: 70 null | 200. p = 0.487 ≥ RF threshold 0.165 → ANEMIA DETECTED, labelled "chosen on the Manual Entry page" |
| C | 3 Hb + 3 optional fields (Test A values) | 1 request: 73 keys, 67 null, only the 6 entered values set | 200. ANEMIA DETECTED, 99.1% (LR); warning "5 of 8 optional fields…" |
| D | All optional fields missing; Dummy model; Hb 13.5 / 13.1 / 13.0 | 1 | 200. ANEMIA DETECTED, 19.8% (the Dummy model always predicts class 1); the baseline warning is shown |
| E | Hb T2 missing | **0** | Error on the Hb T2 field; no request sent |
| F | Empty form | **0** | Error banner, 3 field errors, focus moves to Hb T1 |
| Range | Hb 45, age 5 | **0** | Submission is blocked correctly, but the Hb field says "Required. Enter the measured value." instead of a range message → **BUG-02** |

### B.4 Error, loading and persistence states
- **Prediction failure** (the request was made to fail in the browser):
  - An error banner appears.
  - The previous result is cleared.
  - History is not polluted.
  - The Dashboard shows no result cards.
  - The mascot state changes to `error`.
- **Backend stopped** (the real server process was stopped):
  - Dashboard: the stored result card plus "Could not load the model evaluation…".
  - Models: an error message.
  - Manual Entry: "Could not load the prediction form", with the start command and a Retry button.
  - History: still works.
  - After restarting the backend, the form loads again.
- **Page refresh:**
  - The result and 4 History records persist.
  - The mascot greets the user and does **not** replay the result clip.
- **Model selector:** resets to Logistic Regression when the page is revisited.

### B.5 Console
- **Dev server:** no errors. The only warnings are:
  - The Tailwind CDN "should not be used in production" warning.
  - Two React Router v7 future-flag warnings.
  - React StrictMode duplicates the API calls in development only. The production preview made single calls.
- **Production preview:** only the Tailwind CDN warning.

### B.6 Build
`npm run build` succeeds:
- `index` JS: 322 kB (97 kB gzip).
- three.js chunk: 531 kB (134 kB gzip), with Vite's chunk-size warning.
- CSS: 2.4 kB.
- `dist` folder: about 13 MB in total, mostly the GLB (10.76 MB) and the preview PNG.

---

## C. Backend

**Endpoints exercised:**
- `GET /api/health`, `GET /api/models`, `GET /api/metrics`, `GET /api/dashboard`, `GET /openapi.json`, `POST /api/predict`.
- A wrong HTTP method and an unknown route.

**Results:**
- All 47 API tests passed. The full list is in section J.
- **Validation:** returns 422 with a field-level message and no internal details for every invalid case tested:
  - Hb null, all Hb null, a missing field, an extra field (`patient_name`), a string, a boolean.
  - Hb 50, age −5, an invalid category, a binary field set to 7, an unknown model, no `patient` object.
  - Malformed JSON, NaN, Infinity, an empty body.
- **Wrong method:** `GET /api/predict` returns 405.
- **Unknown route:** returns 404 together with the disclaimer.
- **CORS:** `http://localhost:5173` is allowed. `http://evil.example` is rejected (400, no allow-origin header).
- **Backend log for the whole session:** 177 × `200` on predict and 16 × `422`; all other requests 200/404/405 as expected; **0 errors, 0 tracebacks**. The log after the restart was also clean.
- **Latency:**
  - Predict 37–255 ms. The first call took 255 ms; warm calls took about 40–85 ms.
  - Health 136 ms on the first call; the other GET endpoints took 5–21 ms.
- **Not executed – inspected only:** the training endpoints listed in OpenAPI were **not** called, because calling them starts CPU-heavy model training and the audit rules ban destructive tests. They are reported under BUG-03.

---

## D. ML Integration

| Check | Result |
|---|---|
| Best model shown | Logistic Regression. Taken from `/api/models` → `model_index.json` `recommended_model`; not hard-coded. |
| Selection rule | Highest mean CV ROC-AUC: LR 0.9141, RF 0.9098, DT 0.9063, Bagging 0.9055. The API matches the argmax. |
| Metrics shown | Come from `/api/metrics` and match the saved `results/metrics.json` value for value (0 mismatches). At threshold 0.530, LR on the test set: 0.799 / 0.495 / 0.887 / 0.636 / 0.766 / 0.919. Test set: n = 1250, 247 positives. |
| Reproducibility | 30 held-out test patients × 5 models = 150 live calls. They match the saved `test_predictions.csv`: maximum probability difference 2.78e-17, 0 class mismatches. |
| Determinism | Two identical requests return the identical probability. |
| Both outcomes from the default model | Low-Hb input gives class 1, p = 0.9883. Normal Hb (13.2 / 12.6 / 12.8) gives class 0, p = 0.0297. Both are real backend responses. |
| Hb T3 sweep (T1 12.0, T2 11.5) | Probability falls steadily as Hb rises. The class flips between 11.0 g/dL (p 0.667, class 1) and 11.5 g/dL (p 0.398, class 0). |
| Imputation | `imputed_inputs` matches exactly the null inputs: 62 / 70 / 67 for cases A / B / C. |
| Thresholds | Each model's `predicted_class` equals `probability ≥ operating_threshold`, checked for all 10 Test A/B calls. |
| Artifacts | The 33 baseline SHA-256 hashes (models, results, processed data, `FEATURE_SCHEMA.md`) are still OK after the audit. |

**Observation: how much the optional fields affect each model.** Each of the 8 optional fields was varied across its range, one at a time, with the other inputs fixed. "Probability change" means the change in predicted anemia probability.
- **Logistic Regression:** only `second_trimester_anatomy_scan` has an effect (change 0.060). The other 7 optional fields change the probability by **0.000**.
- **Decision Tree:** all 8 fields have 0.000 effect.
- **Random Forest:** small effects, ≤ 0.017.
- **Bagging:** larger effects, for example fasting glucose 0.157, BMI 0.096, systolic BP 0.051.

So the UI warning that a prediction "may be less reliable" when optional fields are blank overstates the effect for LR and DT. This is BUG-05. It comes from the trained models; it is not a fault in the integration.

**Observation (not a bug):** Random Forest operates at threshold 0.165. A probability of 48.7% is therefore displayed as ANEMIA DETECTED. This is correct per the operating threshold, and the threshold is shown, but it may surprise an audience.

---

## E. Mascot / Animation

**Asset:** `public/assets/mascot/CARE_Mascot_Test.glb`, 10.76 MB. It loaded in 363 ms locally. It contains 11 clips, matching `animation_manifest.json` and `mascotAnimations.js`:
- idle, wave, thinking, processing, success, concerned, sleeping, celebration, error.
- no_anemia_result (4.0 s) and anemia_result (4.5 s).

| # | Check | How it was checked | Result |
|---|---|---|---|
| 1 | GLB loads; the mascot reaches the "ready" state | Network and DOM status | PASS |
| 2 | The clip inventory matches the manifest | GLB parsed | PASS (11/11) |
| 3 | Greeting (wave → idle) on a first visit | Clip log | PASS |
| 4 | Anemia result → `anemia_result` | Class-1 response (Test A) | PASS (4535 ms, then idle) |
| 5 | No-anemia result → `no_anemia_result` | Class-0 response (Test B) | PASS (4040 ms, then idle) |
| 6 | Switching from anemia to no-anemia | Consecutive predictions | PASS |
| 7 | Switching from no-anemia to anemia | Case B after Case A | PASS |
| 8 | The same anemia result repeated replays the clip | Case D after Case B | PASS |
| 9 | Refreshing does not replay the result clip | Reload | PASS (greets instead) |
| 10 | Navigating away and back | Route change | PASS (wave) |
| 11 | Interrupted by Clear during `anemia_result` | Clicked Clear | PASS (idle immediately; caption reset) |
| 12 | A prediction 0.5 s after the previous one | Rapid second prediction | PASS (the correct clip played) |
| 13 | No WebGL leak | 20 navigation cycles | PASS (one canvas; no context-loss warnings; heap 42.0 → 45.8 MB) |
| 14 | Canvas size, aspect ratio and DPR | Measured | Size and aspect PASS. A DPR change is **not** applied until remount → **FAIL (BUG-07, Low)** |
| 15 | Manual Entry mascot states (idle → thinking → error) | DOM `data-mascot-state` | PASS. It is a static PNG, so the `processing` clip is never visible (see I.3). |

**Inspected – not executed:**
- If the GLB fails to load, the mascot falls back to the preview PNG.
- A missing clip falls back to idle, with a `console.warn`.
- With `prefers-reduced-motion`, the mascot shows a still frame.

---

## F. Responsive

Tested in the browser pane at **375, 768, 1024, 1280 and 1920 px** on the Dashboard (before and after a prediction), Manual Entry, Models and History.

| Width | Horizontal overflow | Overlaps | Notes | Result |
|---|---|---|---|---|
| 375 | None | None | Single column; the nav shows icons only; the result list stacks | PASS |
| 768 | None | None | Two columns (mascot left; Enter and Result right) | PASS |
| 1024 | None | None | All nav links visible (one earlier screenshot frame was transient; re-measured) | PASS |
| 1280 | None | None | Reference layout from B.2 | PASS |
| 1920 | None | None | Content centred within the maximum width | PASS |

Doughnut charts are 84 px on the Dashboard and at least 72 px on the Models page. Their labels are readable at all widths.

**Performance:**
- **Initial load (dev):** DOMContentLoaded 424 ms; GLB 363 ms (local).
- **Long tasks:** the Dashboard mount once blocked the main thread for 655 ms (dev build, first GLB parse; a later mount showed 0 ms) → BUG-08 (Low). Models page: 137 ms.

---

## G. Security & Data Handling

| Check | Result |
|---|---|
| Browser storage | Only `localStorage["care.history.v1"]` and `sessionStorage["care.manualPrediction.v1"]`. No cookies. |
| Clinical data in History | **None.** History record keys: id, type, timestamp, model_key, model, predicted_class, predicted_label, probability, threshold, imputed_count, blank_optional_count, optional_total, run_id. There are no Hb values, ages or names. |
| Session result | The API response only, which holds no raw inputs. It is cleared when the tab closes. |
| Patient name or ID | No field exists for them. The API also rejects an extra `patient_name` field (422). |
| URL parameters | No clinical data in URLs. The result is passed by router state and sessionStorage. |
| Error responses | Never expose stack traces or file paths, including for malformed JSON, NaN and Infinity. |
| CORS | Allowlist only (localhost:3000 and localhost:5173). |
| Input plausibility | The server enforces it (422), independently of the client. |
| Exposed write endpoints | The dataset upload and training endpoints are still mounted (BUG-03). |
| Third-party requests | Tailwind CDN and Google Fonts. Font requests reveal the visitor's IP address to Google (related to BUG-01). |

No destructive tests were performed. There was no load testing, no fuzzing of the training endpoints and no file uploads.

---

## H. Bugs Found

Severity scale:
- **Critical:** core function broken.
- **High:** likely to spoil a demo.
- **Medium:** misleading or risky behaviour.
- **Low:** cosmetic or edge case.

### BUG-01: The UI depends on internet CDNs and is unstyled offline (High)
- **Description:** Styling comes from the Tailwind *runtime* CDN (`cdn.tailwindcss.com`), and the fonts and Material Symbols come from Google Fonts. The production `dist/index.html` has the same dependency.
- **Steps:**
  1. Block the CDN requests (simulated by removing the injected Tailwind style and the font links).
  2. Load any page.
- **Expected:** The app looks the same without internet access.
- **Actual:** The page is completely unstyled. Icons appear as text ligatures ("fav", "ed", "tra").
- **File / component:** `frontend/index.html`; affects all pages.
- **Recommended fix:** Bundle Tailwind locally at build time and self-host the fonts and icon font. This needs the Tailwind package (an install), so it needs approval. **Interim workaround:** make sure the demo machine has internet access, and check it before presenting.

### BUG-02: An out-of-range Hb shows "Required" instead of a range message (Medium)
- **Description:** The client-side coercion error is replaced by the "required" text for non-nullable fields.
- **Steps:** On Manual Entry, enter Hb T1 = 45 and press Predict.
- **Expected:** "Value must be between … and … g/dL."
- **Actual:** "Required. Enter the measured value." Submission is correctly blocked, and no request is sent.
- **File / component:** `frontend/src/pages/ManualEntryPage.jsx`, around line 138: `errs[name] = def.nullable ? \`Value ${out.error}.\` : 'Required. Enter the measured value.';`
- **Recommended fix:** Show "Required" only when the value is empty. Otherwise show `Value ${out.error}.` This is a one-line change.

### BUG-03: The dataset upload and training endpoints are still exposed (Medium, security)
- **Description:** The UI is manual-entry only, but `backend/app/main.py` still mounts the datasets router. Its 8 dataset and run endpoints, including training, appear in OpenAPI.
- **Steps:** Open `/openapi.json` and look at the `/api/datasets…` and run paths. They were **not** invoked, under the non-destructive rule.
- **Expected:** No unauthenticated endpoint can start CPU-heavy work.
- **Actual:** Anyone who can reach the API could upload data and start training.
- **File / component:** `backend/app/main.py` (router include) and the datasets router.
- **Recommended fix:** Stop including the router, or put it behind a configuration flag that is off by default. This is a backend change, so it needs approval.

### BUG-04: The Dummy baseline can be selected for patient predictions and always says ANEMIA DETECTED (Medium, usability)
- **Steps:** On Manual Entry, select Dummy and enter healthy Hb (13.5 / 13.1 / 13.0).
- **Expected:** Either the baseline cannot be chosen for a patient prediction, or its result is clearly marked as not meaningful.
- **Actual:** ANEMIA DETECTED, 19.8%. A warning is shown, but the headline result is still alarming.
- **File / component:** the Manual Entry model `<select>` in `ManualEntryPage.jsx`.
- **Recommended fix:** Hide Dummy from the patient selector. It stays on the Models page as the baseline.

### BUG-05: The missing-optional-field warning overstates its effect for LR and DT (Medium, ML transparency)
- **Description:** "N of 8 optional fields were left blank – prediction may be less reliable" appears even though 7 of the 8 fields have no effect on LR, and none affect DT (section D).
- **Steps:** Run Case C with LR, then fill in the remaining optional fields.
- **Expected:** The wording matches the actual model behaviour.
- **Actual:** The probability does not change, but the warning implied it could.
- **File / component:** the Dashboard `PredictionResultCard` warning text.
- **Recommended fix:** Use neutral wording, for example "N optional fields were imputed from training data". No model change is needed.

### BUG-06: Error messages hard-code "port 8000" (Low)
- **Steps:** Run the frontend against a backend on another port (8010 in this audit), then stop the backend.
- **Expected:** The message names the configured backend.
- **Actual:** "Cannot reach the CARE backend. Is it running on port 8000?"
- **File / component:** `frontend/src/api/careApi.js`; the Manual Entry and Dashboard error UI.
- **Recommended fix:** Drop the port from the message, or derive it from the configuration.

### BUG-07: The mascot renderer ignores a change in device pixel ratio (Low)
- **Steps:** With the Dashboard open, change the DPR from 1.25 to 2 (zoom, or move the window to another monitor).
- **Expected:** The canvas buffer is updated to host size × the new DPR.
- **Actual:** The buffer keeps the old ratio until remount, so the mascot looks slightly soft.
- **File / component:** `CareMascot` (three.js renderer setup).
- **Recommended fix:** Call `renderer.setPixelRatio(window.devicePixelRatio)` in the resize handler.

### BUG-08: Main-thread block when the Dashboard first mounts (Low, performance)
- **Actual:** One long task of 655 ms (dev build, first GLB parse and scene setup). A later mount showed none.
- **File / component:** `CareMascot` / GLTF load.
- **Recommended fix:** Optional. Defer the mascot initialisation until idle, or compress the GLB (meshopt/Draco), which needs a tool and approval.

### BUG-09: Deleting a single History record has no confirmation or undo (Low)
- **Steps:** On History, click delete on one record.
- **Expected:** A confirmation or undo, consistent with "Delete all".
- **Actual:** The record is removed immediately.
- **File / component:** `HistoryPage`.
- **Recommended fix:** Add an undo toast or an inline confirmation.

### BUG-10: React Router future-flag warnings in the console (Low)
- **Actual:** Two "v7_startTransition" / "v7_relativeSplatPath" warnings in dev.
- **Recommended fix:** Pass the `future` flags to the router.

**Severity totals:** Critical 0, High 1, Medium 4, Low 5.

---

## I. Improvement Recommendations

These are suggestions, kept separate from the confirmed bugs above. **None have been implemented. Each needs your approval.**

### I.1 Must fix before the demonstration
1. **BUG-01: internet dependency.** At minimum, confirm the demo machine is online and load the app once beforehand. The proper fix is to bundle the styles and fonts locally, which needs the Tailwind package installed and your approval.
2. **BUG-02: wrong validation message.** A one-line frontend fix. A demo of the validation would show "Required" for a filled-in field.

### I.2 Should improve
1. BUG-04: remove Dummy from the patient model selector.
2. BUG-05: reword the missing-optional-field warning.
3. BUG-03: unmount the dataset and training endpoints, or put them behind a flag.
4. BUG-06: neutral "backend unreachable" text.
5. Explain on the result card that the threshold is model-specific. For example, RF flags anemia at 16.5%, which explains why "48.7% → ANEMIA DETECTED".

### I.3 Optional future enhancements
1. Use the animated GLB mascot on Manual Entry, so the `thinking`/`processing` clips are visible while a prediction runs. Today that page shows a static PNG.
2. Lazy-load or compress the 10.76 MB GLB and the 531 kB three.js chunk (BUG-08 and the build warning).
3. BUG-07 (DPR), BUG-09 (undo) and BUG-10 (router flags).
4. Remove the unused `run_id` field from History records (left over from the upload feature).
5. Note for users that History is stored per browser and per origin/port, so dev (5173) and preview (4173) have separate histories.
6. Add automated frontend tests (would need a test runner, which means an install and your approval).

---

## J. Test Results

**Totals:** 95 tests: 92 PASS, 3 FAIL.

**Evidence sources:**
- API JSON results and the backend log were kept in the session scratchpad.
- Browser checks used DOM measurements, network capture and the clip log in the browser pane.

### J.1 API / ML tests (47 – all PASS)
| ID | Test | Expected | Actual | Pass/Fail | Evidence |
|---|---|---|---|---|---|
| API-01 | API: GET /api/health | 200, status ok, 5 models | 200, status=ok, models=['bagging', 'decision_tree', 'dummy', 'logistic_regression', 'random_forest'], default=logistic_regression | PASS | 136 ms |
| API-02 | API: GET /api/models | 200, five approved models, recommended model named | 200, models=['dummy', 'logistic_regression', 'decision_tree', 'random_forest', 'bagging'], recommended=logistic_regression | PASS | 5 ms |
| API-03 | API: recommended model equals saved model_index.json | same model key | api=logistic_regression, model_index=logistic_regression | PASS | api_results.json |
| API-04 | API: recommended model has the highest mean CV ROC-AUC (selection rule) | recommended = argmax CV ROC-AUC (excl. dummy) | cv={'logistic_regression': 0.9141, 'decision_tree': 0.9063, 'random_forest': 0.9098, 'bagging': 0.9055}, argmax=logistic_regression | PASS | api_results.json |
| API-05 | API: GET /api/metrics | 200, five models with operating-threshold results | 200, n=5, test_set={'n': 1250, 'positives': 247} | PASS | 21 ms |
| API-06 | API: /api/metrics values come from saved results/metrics.json | every metric value present in the saved file | mismatches=[] | PASS | api_results.json |
| API-07 | API: GET /api/dashboard (used by Models page) | 200 with chart data | 200, keys=['best_on_test', 'class_distribution', 'clinical_reference_rule', 'confusion_matrices', 'disclaimer', 'evaluated_on', 'false_negative_analysis', 'model_comparison'] | PASS | 5 ms |
| API-08 | API: OpenAPI PatientInput has the 73-input contract | 73 properties | 200, properties=73 | PASS | api_results.json |
| API-09 | API: predict Test A anemia with dummy | 200; class = probability >= threshold | 200, class=1, p=0.1979, thr=0.1978 | PASS | 255 ms; imputed=62 |
| API-10 | API: predict Test A anemia with logistic_regression | 200; class = probability >= threshold | 200, class=1, p=0.9883, thr=0.5296 | PASS | 69 ms; imputed=62 |
| API-11 | API: predict Test A anemia with decision_tree | 200; class = probability >= threshold | 200, class=1, p=0.9464, thr=0.5094 | PASS | 60 ms; imputed=62 |
| API-12 | API: predict Test A anemia with random_forest | 200; class = probability >= threshold | 200, class=1, p=0.8126, thr=0.1647 | PASS | 85 ms; imputed=62 |
| API-13 | API: predict Test A anemia with bagging | 200; class = probability >= threshold | 200, class=1, p=0.836, thr=0.1778 | PASS | 54 ms; imputed=62 |
| API-14 | API: predict Test B no-anemia with dummy | 200; class = probability >= threshold | 200, class=1, p=0.1979, thr=0.1978 | PASS | 58 ms; imputed=62 |
| API-15 | API: predict Test B no-anemia with logistic_regression | 200; class = probability >= threshold | 200, class=0, p=0.0297, thr=0.5296 | PASS | 37 ms; imputed=62 |
| API-16 | API: predict Test B no-anemia with decision_tree | 200; class = probability >= threshold | 200, class=0, p=0.0248, thr=0.5094 | PASS | 37 ms; imputed=62 |
| API-17 | API: predict Test B no-anemia with random_forest | 200; class = probability >= threshold | 200, class=0, p=0.0079, thr=0.1647 | PASS | 75 ms; imputed=62 |
| API-18 | API: predict Test B no-anemia with bagging | 200; class = probability >= threshold | 200, class=0, p=0.0009, thr=0.1778 | PASS | 69 ms; imputed=62 |
| API-19 | API: default model produces BOTH outcomes with controlled inputs | anemia input -> 1, normal input -> 0 | low Hb: 1 (0.9883); normal Hb: 0 (0.0297); model=Logistic Regression | PASS | api_results.json |
| API-20 | API: identical requests give identical probability | same probability | 0.037738529953538665 vs 0.037738529953538665 | PASS | api_results.json |
| API-21 | API: missing-input case A all 11 fields | 200; imputed_inputs lists exactly the null inputs; warning present | 200, imputed=62 (expected 62), warnings=['62 input(s) were not recorded and were imputed from training data.'] | PASS | api_results.json |
| API-22 | API: missing-input case B only 3 Hb | 200; imputed_inputs lists exactly the null inputs; warning present | 200, imputed=70 (expected 70), warnings=['70 input(s) were not recorded and were imputed from training data.'] | PASS | api_results.json |
| API-23 | API: missing-input case C some optional missing | 200; imputed_inputs lists exactly the null inputs; warning present | 200, imputed=67 (expected 67), warnings=['67 input(s) were not recorded and were imputed from training data.'] | PASS | api_results.json |
| API-24 | API validation: one required Hb null | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'hemoglobin_second_trimester', 'message': 'must not be null (this input is required for prediction)', 'type': 'float_type'} | PASS | api_results.json |
| API-25 | API validation: all three Hb null (empty form) | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 3 problem(s), first_error={'field': 'hemoglobin_first_trimester', 'message': 'must not be null (this input is required for prediction)', 'type': 'float_type'} | PASS | api_results.json |
| API-26 | API validation: a field missing from the payload | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), including 1 missing required field(s), first_error={'field': 'bmi', 'message': 'Field required', 'type': 'missing'} | PASS | api_results.json |
| API-27 | API validation: unknown extra field | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'patient_name', 'message': 'unexpected field (not one of the approved inputs)', 'type': 'extra_forbidden'} | PASS | api_results.json |
| API-28 | API validation: string in a numeric field | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'bmi', 'message': 'Input should be a valid number', 'type': 'float_type'} | PASS | api_results.json |
| API-29 | API validation: Hb above plausible range (50) | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'hemoglobin_first_trimester', 'message': 'Input should be less than or equal to 22', 'type': 'less_than_equal'} | PASS | api_results.json |
| API-30 | API validation: negative age | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'maternal_age', 'message': 'Input should be greater than or equal to 10', 'type': 'greater_than_equal'} | PASS | api_results.json |
| API-31 | API validation: invalid category value | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'second_trimester_anatomy_scan', 'message': "Input should be 'abnormal' or 'normal'", 'type': 'literal_error'} | PASS | api_results.json |
| API-32 | API validation: binary field = 7 | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'tobacco_use', 'message': 'Value error, must be 0 or 1', 'type': 'value_error'} | PASS | api_results.json |
| API-33 | API validation: unknown model key | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'model', 'message': "Input should be 'dummy', 'logistic_regression', 'decision_tree', 'random_forest' or 'bagging'", 'type': 'literal_error'} | PASS | api_results.json |
| API-34 | API validation: patient object missing | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), including 1 missing required field(s), first_error={'field': 'patient', 'message': 'Field required', 'type': 'missing'} | PASS | api_results.json |
| API-35 | API validation: boolean in numeric field | 422, field-level error, no internal details | 422, detail=Invalid prediction request: 1 problem(s), first_error={'field': 'bmi', 'message': 'Input should be a valid number', 'type': 'float_type'} | PASS | api_results.json |
| API-36 | API validation: malformed JSON | 422, no crash, no internal details | 422, detail=Invalid prediction request: 1 problem(s) | PASS | api_results.json |
| API-37 | API validation: NaN literal in JSON | 400/422, no crash, no internal details | 422, detail=Invalid prediction request: 1 problem(s) | PASS | api_results.json |
| API-38 | API validation: Infinity literal in JSON | 400/422, no crash, no internal details | 422, detail=Invalid prediction request: 1 problem(s) | PASS | api_results.json |
| API-39 | API validation: empty body | 422, no crash, no internal details | 422, detail=Invalid prediction request: 1 problem(s), including 1 missing required field(s) | PASS | api_results.json |
| API-40 | API: wrong method GET /api/predict | 405 | 405 | PASS | api_results.json |
| API-41 | API: unknown route | 404 without internals | 404, {"detail":"Not Found","disclaimer":"Trained on synthetic data - not for clinical | PASS | api_results.json |
| API-42 | API: backend still healthy after invalid inputs | 200 ok | 200 | PASS | api_results.json |
| API-43 | API CORS preflight from http://localhost:5173 | allowed | 200, allow-origin=http://localhost:5173 | PASS | api_results.json |
| API-44 | API CORS preflight from http://evil.example | not allowed | 400, allow-origin=None | PASS | api_results.json |
| API-45 | ML: live API reproduces saved test-set predictions (30 held-out patients x 5 models) | max \|p_api - p_saved\| < 1e-9 and identical classes | calls=150, max_prob_diff=2.78e-17, class_mismatches=0, errors=[] | PASS | api_results.json |
| API-46 | ML: recommended model predicts both classes on the held-out test set | {0, 1} | [0, 1] | PASS | api_results.json |
| API-47 | ML: Hb-only sweep of 3rd-trimester Hb (T1 12.0, T2 11.5), default model | probability falls as Hb rises; both classes occur | [(8.5, 0.998, 1), (9.0, 0.994, 1), (9.5, 0.982, 1), (10.0, 0.948, 1), (10.5, 0.858, 1), (11.0, 0.667, 1), (11.5, 0.398, 0), (12.0, 0.202, 0), (12.5, 0.088, 0), (13.0, 0.036, 0)] | PASS | api_results.json |

### J.2 Browser and system tests (48 – 45 PASS, 3 FAIL)
| ID | Test | Expected | Actual | Pass/Fail | Evidence |
|---|---|---|---|---|---|
| UI-01 | Dashboard first load | Mascot and welcome; Enter card only; no result cards | As expected; no broken images | PASS | DOM query; screenshot |
| UI-02 | Console on load | No errors | 0 errors; warnings only (Tailwind CDN, 2 router flags) | PASS | Console log |
| UI-03 | Case F: empty submit | No request; errors; focus | 0 requests; banner; 3 field errors; focus on Hb T1 | PASS | Network log; `document.activeElement` |
| UI-04 | Case E: Hb T2 missing | No request; Hb T2 error | As expected | PASS | Network log |
| UI-05 | Out-of-range Hb 45 / age 5 | Blocked with a range message | Blocked, but Hb says "Required…" | **FAIL** | DOM error text (BUG-02) |
| UI-06 | Test A request payload | 73 keys; blanks null | 73 keys; 67 null; 6 values | PASS | Captured request body |
| UI-07 | Test A result on Dashboard | Shows the API response | ANEMIA DETECTED 99.1%; LR; "5 of 8" warning (API p = 0.990856, class 1) | PASS | DOM vs response |
| UI-08 | Test A mascot clip | `anemia_result`, then idle | 4535 ms, then idle | PASS | Clip log |
| UI-09 | Test B (Case A, all 11 fields) | Shows the API response | NO ANEMIA DETECTED 3.0%; 62 null; no warning | PASS | DOM vs response |
| UI-10 | Test B mascot clip | `no_anemia_result`, then idle | 4040 ms, then idle | PASS | Clip log |
| UI-11 | Case B: Hb only, RF | Shows the API response; model label | p 0.487 ≥ 0.165 → ANEMIA; "chosen on the Manual Entry page" | PASS | DOM vs response |
| UI-12 | Case D: Dummy | Shows the API response; Dummy warning | ANEMIA 19.8%; baseline warning | PASS | DOM vs response |
| UI-13 | Repeated anemia result | Clip replays | Replayed | PASS | Clip log |
| UI-14 | Layout after prediction (1280) | Enter → Result in the right column; best model full width below | (438,158) → (438,350); best at (24,784) | PASS | `getBoundingClientRect` |
| UI-15 | Auto-scroll to the result | The result card scrolls into view | Scrolled to the card after the evaluation loaded | PASS | `scrollY`; screenshot |
| UI-16 | Best-model card | The recommended model from the API | Logistic Regression | PASS | DOM vs `/api/models` |
| UI-17 | Dashboard metrics | Equal to `/api/metrics` | 0.799 / 0.495 / 0.887 / 0.636 / 0.766 / 0.919 @ 0.530 | PASS | DOM vs API |
| UI-18 | Refresh persistence | Result and History kept; no clip replay | Kept; greeting only | PASS | Reload + clip log |
| UI-19 | Navigate away and back | Greeting clip | wave → idle | PASS | Clip log |
| UI-20 | Prediction request failure | Error; old result cleared; History unchanged | As expected; mascot state `error` | PASS | DOM, storage |
| UI-21 | Models page values | 5 cards; values match the API | 60/60 doughnut values match; only LR badged | PASS | DOM vs API |
| UI-22 | Models "Detailed analysis" | Renders; no NaN | 39 SVGs; no NaN | PASS | DOM scan |
| UI-23 | History records | Saved; no clinical data | 4 records; non-clinical keys only | PASS | localStorage dump |
| UI-24 | History time display | Local time | 11:14 IST = 05:44 UTC | PASS | DOM vs timestamp |
| UI-25 | History filters | Correct counts | 3 / 1 / 1 | PASS | DOM |
| UI-26 | History delete all and empty state | Confirmation, then empty state | As expected | PASS | DOM |
| UI-27 | Navigation and routing | All links; back/forward; unknown route → `/` | As expected | PASS | URL + DOM |
| UI-28 | Header popovers | Open and close | Notifications and Clinician work | PASS | DOM |
| UI-29 | Clear during `anemia_result` | Stop; idle; caption reset | As expected | PASS | Clip log |
| UI-30 | Prediction 0.5 s after the last | Correct new clip | `no_anemia_result` | PASS | Clip log |
| UI-31 | 20 navigation cycles | No WebGL leak or errors | 1 canvas; 0 warnings; heap 42.0 → 45.8 MB | PASS | Console; `performance.memory` |
| UI-32 | Canvas size and aspect | Fills the host; correct aspect | As expected; buffer = host × DPR at mount | PASS | Measured |
| UI-33 | DPR change 1.25 → 2 | Buffer updates | Kept the old ratio | **FAIL** | Measured (BUG-07) |
| UI-34 | Responsive 375 px | No overflow or overlap | None | PASS | `scrollWidth`; rect checks |
| UI-35 | Responsive 768 px | Two columns; no overflow | As expected | PASS | Same |
| UI-36 | Responsive 1024 px | No overflow; nav complete | As expected | PASS | Same |
| UI-37 | Responsive 1280 px | No overflow | As expected | PASS | Same |
| UI-38 | Responsive 1920 px | No overflow | As expected | PASS | Same |
| UI-39 | Browser storage contents | Only the 2 CARE keys; no inputs | As expected; no cookies | PASS | Storage dump |
| UI-40 | CDN unavailable | App still styled | Unstyled; icon ligatures shown as text | **FAIL** | Screenshot (BUG-01) |
| UI-41 | Production build: prediction | Works; single API calls | ANEMIA 99.1%; `anemia_result`; 1 call | PASS | `vite preview` 4174 network log |
| UI-42 | Production build: deep link `/history` | Loads | Loads | PASS | Browser |
| UI-43 | Backend stopped | Graceful errors on every page | Dashboard / Models / Manual Entry errors; History OK | PASS | DOM |
| UI-44 | Backend restarted | Recovers | Form loads after restart | PASS | DOM |
| UI-45 | `npm run build` | Succeeds | Succeeds; chunk-size warning only | PASS | Build output |
| UI-46 | Backend log review | No server errors | 0 errors, 0 tracebacks | PASS | uvicorn log |
| UI-47 | Model artifact integrity | Hashes unchanged | 33/33 OK | PASS | `sha256sum -c` |
| UI-48 | GLB clip inventory | 11 clips = manifest | 11/11 | PASS | GLB JSON chunk |

---

## K. Final Verdict

### **Ready after minor fixes**

**Reasons it works:**
- Every core flow works end to end against the real backend and the saved models: form, validation, 73-key request, prediction, result, best model, metrics and History. There are **no Critical bugs**.
- Both outcomes were produced from genuine model responses, and the matching mascot clips play correctly. Switching between outcomes, interruptions, repeats and refreshes are handled.
- The ML integration is faithful: the API reproduces the saved test predictions exactly, the metrics match the saved results, and the model artifacts are unchanged.
- No overflow or overlap at 375–1920 px. No clinical data is stored in the browser.

**Reasons for "after minor fixes":**
1. **BUG-01 (High):** without internet access the UI is unstyled. For a demo, ensure internet access, or approve bundling the styles and fonts locally.
2. **BUG-02 (Medium):** the wrong message for an out-of-range Hb, which is visible if validation is demonstrated.
3. **BUG-04 and BUG-05:** worth fixing before a clinical audience, because they can produce misleading headlines or warnings.

---

## Changes made during this audit
- **Source code, models, results, data and backend:** no changes.
- **`.claude/launch.json`:** two temporary preview configurations (ports 5174 and 4174, pointing at the test backend on 8010) were added for testing and then removed. The file is back to its original single `care-frontend` entry.
- **Temporary test scripts and logs:** kept in the session scratchpad only, outside the project.
- **Test processes:** all test servers were stopped at the end.
