# CARE – Bug Fix Report

**Date:** 2026-12-08
**Scope:** Six bugs from `CARE_FINAL_AUDIT_REPORT.md`: BUG-02, BUG-03, BUG-04, BUG-05, BUG-07 and BUG-10.
**Out of scope:** no other bugs were changed. BUG-01, BUG-06 and BUG-09 remain open (see "Remaining issues").
**Follow-up:** BUG-08 (mascot loading blocked the main thread) was fixed afterwards in a separate request; see section 6.

> The disclaimer *"Trained on synthetic data – not for clinical use."* is unchanged. It appears in the app banner, the result card and every API response, including 404s.

---

## 1. Summary

| Bug | Fix | Files | Result |
|---|---|---|---|
| BUG-02 | An empty Hb field and an out-of-range Hb value now get different messages. The limits come from the backend schema. | `frontend/src/pages/ManualEntryPage.jsx` | Fixed and verified |
| BUG-03 | The dataset upload and training router is off by default. It can be switched on with `CARE_ENABLE_DATASET_ROUTES`. | `backend/app/main.py`, `backend/tests/test_api_datasets.py`, `backend/tests/test_api.py` | Fixed and verified |
| BUG-04 | The Dummy Classifier is removed from the Manual Entry model selector only. | `frontend/src/pages/ManualEntryPage.jsx` | Fixed and verified |
| BUG-05 | The missing-input warning is replaced with neutral wording plus the actual count. | `frontend/src/pages/DashboardPage.jsx` | Fixed and verified |
| BUG-07 | The mascot renderer now follows device pixel ratio (DPR) changes. | `frontend/src/components/mascot/CareMascot.jsx` | Fixed and verified (see the note on the monitor-move case) |
| BUG-10 | React Router v7 future flags are set for the installed v6.30.6. | `frontend/src/main.jsx` | Fixed and verified |

**Not touched:**
- Models, results, processed data, `FEATURE_SCHEMA.md`.
- Algorithms, thresholds, the target definition, the selection method.
- The 11-field form, the Stitch template, the Lavender Clay styling, the Dashboard layout.
- The GLB mascot and its 11 clips.
- Packages: nothing installed. Files: nothing deleted.

---

## 2. Bug details

### BUG-02: Incorrect haemoglobin validation message
**Original cause.** In `ManualEntryPage.jsx`, every coercion error on a non-nullable field was replaced by one fixed string:

```js
if (out.error) errs[name] = def.nullable ? `Value ${out.error}.` : 'Required. Enter the measured value.';
```

The three Hb fields are the only non-nullable fields on the form. So an Hb of 45 showed "Required…" even though the field was filled in.

**Change** (`ManualEntryPage.jsx`, in `onSubmit`):

```js
if (!out.error) patient[name] = out.value;
else if (def.nullable) errs[name] = `Value ${out.error}.`;
else if (String(values[name] ?? '').trim() === '') errs[name] = 'This field is required.';
else errs[name] = `Enter a haemoglobin value within the permitted range (${def.min}–${def.max}${def.unit ? ` ${def.unit}` : ''}).`;
```

**Details:**
- The limits shown are `def.min` and `def.max`, read from the backend OpenAPI schema (`app/input_limits.py`): 3–22 g/dL. They were not invented or changed.
- The range check itself is still `coerceValue` in `lib/patientSchema.js`, which is unchanged.
- The backend's validation is unchanged: it still returns 422 for −1, 0, 50 and null (tests API-25 to API-28).
- The optional fields keep their existing messages.
- The three required Hb fields are unchanged.

### BUG-03: Unused dataset-training endpoints exposed
**Original cause.** `create_app()` in `backend/app/main.py` always called `app.include_router(datasets.router)` and always started a `DatasetService` (the training executor). So 8 upload, train and score endpoints were reachable even though the frontend is manual-entry only.

**Change** (`backend/app/main.py`):
- New helper `dataset_routes_enabled(explicit=None)`. It reads the environment variable **`CARE_ENABLE_DATASET_ROUTES`**: only `1`, `true`, `yes` or `on` (in any case) enable the routes. The default is disabled.
- `create_app(..., enable_dataset_routes: bool | None = None)` gets a new keyword argument. `None` means "use the environment variable". This follows the app's existing configuration pattern (`CARE_MODELS_DIR`, `CARE_CORS_ORIGINS`, …), so no new dependency was added.

**When the routes are disabled (the default):**
- The datasets router is **not mounted**.
- No `DatasetService` or training executor is created; `app.state.dataset_service` is `None`. The shutdown code handles `None`.
- The `datasets` and `runs` tags, and the dataset bullet in the API description, are left out of OpenAPI.
- The startup log line says `dataset routes disabled` or `ENABLED`.

**Dataset code:** none was deleted. `app/routes/datasets.py`, `services/dataset_service.py` and their imports are intact.

**Test files changed (needed so the existing tests keep working):**
- `tests/test_api_datasets.py`: its `create_app(...)` call now passes `enable_dataset_routes=True`. That module tests those endpoints on purpose.
- `tests/test_api.py`: new test `test_dataset_routes_disabled_by_default`. It checks:
  - No dataset or run paths appear in OpenAPI.
  - `POST /api/datasets` and `POST /api/datasets/x/train` return 404.
  - No dataset service is created.
  - Health returns 200.
  - With `enable_dataset_routes=True`, the routes reappear.

**How an administrator can re-enable the old routes** (this is also documented in the `main.py` docstring):

```powershell
$env:CARE_ENABLE_DATASET_ROUTES = "1"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In code, call `create_app(enable_dataset_routes=True)`. Remove the environment variable, or set it to `0`, to disable the routes again. The frontend no longer uses these routes.

### BUG-04: Dummy Classifier selectable for patient predictions
**Original cause.** `ModelSelect` lists every model returned by `GET /api/models`, including the chance-level `dummy` baseline. Picking it always gave ANEMIA DETECTED.

**Change** (`ManualEntryPage.jsx` only):
- Added the constant `BASELINE_MODEL_KEY = 'dummy'`, which matches the backend's `ModelKey`.
- The model list passed to `ModelSelect` is filtered to drop that key.
- If the recommended model were ever the baseline, the default falls back to the first remaining model. Today the default is still Logistic Regression.

**What stays the same:**
- `ModelSelect.jsx` is not changed. It is only used on Manual Entry.
- The Models page still shows all 5 models, including Dummy.
- The Dummy model itself is not deleted or retrained.
- The backend still accepts `dummy` (API behaviour is unchanged).

### BUG-05: Misleading missing-input warning
**Original cause.** The Dashboard result card said "…filled them in from its training data, so this result may be less reliable" whenever an optional field was blank. For LR and DT, most optional fields have no effect, so this overstated the impact.

**Change** (`DashboardPage.jsx`, `PredictionResultCard`). The text is now:

> Some optional inputs were missing and were imputed using the training data (N of 8 optional fields left blank).

**Details:**
- It is still shown **only** when `form_blank_optional` is non-empty. That is the list of optional form fields the user actually left blank, recorded at submit time. The frontend does not compute or fill in any values.
- The backend's own response fields are passed through unchanged: `imputed_inputs`, `warnings` and the Dummy warning.
- The wording no longer claims the result is less reliable.

### BUG-07: Mascot pixel ratio not updated
**Original cause.** In `CareMascot.jsx`, `renderer.setPixelRatio()` was called only once, at mount. On resize, `renderer.setSize()` reused the old ratio. A DPR change (browser zoom, a different monitor, mobile emulation) therefore left the drawing buffer at the old density until the component remounted.

**Changes** (`CareMascot.jsx`, inside the existing setup effect; the renderer is not recreated):
1. `pixelRatio()` returns `min(devicePixelRatio, 2)`, the same cap as before.
2. `resize()` calls `renderer.setPixelRatio(...)` before `setSize(...)`, and only when the ratio has changed. The canvas CSS size and aspect logic are unchanged.
3. A DPR watcher: `matchMedia('(resolution: <dpr>dppx)')` with one `change` listener. On a change it re-arms the query for the new DPR, so exactly one listener exists at any time, and then calls `resize()`. This covers DPR changes that don't resize the host element.
4. Cleanup removes the listener. The ResizeObserver and IntersectionObserver cleanup is unchanged.

**What stays the same:**
- The GLB file, the clip map and all 11 clips.
- Clip switching.
- The reduced-motion and fallback paths.

### BUG-10: React Router future-flag warnings
**Original cause.** `<BrowserRouter>` in `main.jsx` had no `future` prop. React Router 6.30.6 warns about `v7_startTransition` and `v7_relativeSplatPath`.

**Change:**

```jsx
<BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
```

**Details:**
- These are the two flags that apply to `BrowserRouter` in the installed 6.30.6. The other v7 flags apply only to data routers, which this app does not use.
- `v7_relativeSplatPath` changes behaviour only for relative links inside splat routes. The app's only splat route is `path="*"`, which redirects to the absolute path `"/"`, so navigation is unchanged.
- Route paths are unchanged, and React Router was not upgraded.

---

## 3. Tests performed

**Setup:**
- Backend: the real app started with the standard command, `python -m uvicorn app.main:app --port 8000`, with no environment variables (so the default configuration).
- Frontend: Vite dev server on port 5173, plus the production build served by `vite preview` on port 4173.
- Browser: the built-in Chromium pane.
- Backend API checks: a Python stdlib script.

Every result below was executed.

### 3.1 Backend unit tests (unittest)
| Test | Expected | Actual | Result |
|---|---|---|---|
| `tests.test_api` + `tests.test_api_datasets` | All pass | Ran 67 tests: OK (includes the new disabled-by-default test and the dataset tests with the flag on) | PASS |
| Full backend suite (`unittest discover -s tests`) | All pass | **Ran 167 tests in 74.4 s: OK** | PASS |

### 3.2 API regression against the running backend (default configuration): 28/28 PASS
| ID | Test | Expected | Actual | Result |
|---|---|---|---|---|
| API-01 | GET /api/health | 200, 5 models | 200, ok, n=5, default=logistic_regression | PASS |
| API-02 | GET /api/models | 5 models incl. Dummy; LR recommended | 200, `[dummy, logistic_regression, decision_tree, random_forest, bagging]`, recommended=LR | PASS |
| API-03 | GET /api/metrics | 200, 5 models | 200, n=5 | PASS |
| API-04 | GET /api/dashboard | 200 | 200 | PASS |
| API-05 | OpenAPI paths by default | No dataset or run paths; 73 inputs | Paths = dashboard, health, metrics, models, predict; 73 inputs | PASS |
| API-06 | Disclaimer in the OpenAPI description | Present | Present | PASS |
| API-07 to API-14 | POST /api/datasets; GET /api/datasets/abc; POST …/train; POST …/predict; GET /api/runs; GET /api/runs/abc; GET /api/runs/abc/results; POST /api/runs/abc/predict | 404 | All 404 (with the disclaimer) | PASS (8) |
| API-15 to API-18 | Test A (low Hb) with LR / DT / RF / Bagging | 200; class consistent with the threshold | Class 1 for all (p 0.9906 / 0.9464 / 0.8265 / 0.8529) | PASS (4) |
| API-19 to API-22 | Test B (normal Hb) with LR / DT / RF / Bagging | 200; class consistent with the threshold | Class 0 for all (p 0.0297 / 0.0248 / 0.0076 / 0.0009) | PASS (4) |
| API-23 | Test A, default model | Real backend response | LR, class 1, p 0.9906 | PASS |
| API-24 | Test B, default model | Real backend response | LR, class 0, p 0.0297 | PASS |
| API-25 to API-28 | Backend Hb validation unchanged (−1, 0, 50, null) | 422 | 422 for all 4 (≥ 3 / ≥ 3 / ≤ 22 / must not be null) | PASS (4) |

The backend log for this run has **0 errors or tracebacks**. The dataset paths were logged as 404.

### 3.3 Browser and system tests: 28/28 PASS
| ID | Test (requested item #) | Expected | Actual | Result |
|---|---|---|---|---|
| B-01 | Dummy absent from Manual Entry (#7) | 4 models; LR default | Options: LR — Recommended, DT, RF, Bagging; LR selected | PASS |
| B-02 | All Hb empty (#1) | "This field is required." × 3 | Exactly that × 3; banner shown | PASS |
| B-03 | Hb T2 empty (#1) | Required message on T2 only | As expected | PASS |
| B-04 | Hb T1 = −1 (#2) | Range message | "Enter a haemoglobin value within the permitted range (3–22 g/dL)." | PASS |
| B-05 | Hb T2 = 0 (#2) | Range message | As above | PASS |
| B-06 | Hb T3 = 45 (#2) | Range message | As above | PASS |
| B-07 | T1 = 50 with T2 empty (#1, #2) | Range message on T1; required message on T2 | As expected | PASS |
| B-08 | No request is sent for invalid forms | 0 predict requests; focus on the first invalid field | 0 requests for B-02 to B-07; focus on Hb T1 | PASS |
| B-09 | Real typing (45, −1, empty) and a click on PREDICT ANEMIA | Correct messages on screen | Screenshot shows the range message on T1 and T3 and the required message on T2 | PASS |
| B-10 | Valid prediction, anemia, LR (#3, #4, #6) | 73-key request; real result; warning with count | 73 keys; ANEMIA DETECTED 99.3%; warning shows "6 of 8 optional fields left blank" | PASS |
| B-11 | Anemia mascot clip at 1280 px (#13) | `anemia_result`, then idle | `anemia_result` for 4558 ms, then idle | PASS |
| B-12 | No-anemia, all 11 fields (#5, #6, #14) | No warning; `no_anemia_result`, then idle | NO ANEMIA DETECTED 3.0%; no warning; `no_anemia_result` for 4063 ms, then idle | PASS |
| B-13 | Hb only with RF (#6) | Warning shows 8 of 8; model label | NO ANEMIA DETECTED 1.5%; "Random Forest"; "8 of 8" | PASS |
| B-14 | DPR 1.25 → 2 (mobile preset) (#12) | Buffer = host × 2; 1 canvas | Host 311×240 → buffer 622×480; 1 canvas | PASS |
| B-15 | DPR 2 → 1.25 (back to 1280 px) (#12) | Buffer = host × 1.25 | Host 340×330 → buffer 425×412 (expected 425×413; 1 px rounding) | PASS |
| B-16 | No-anemia clip after the DPR changes (#12, #14) | Plays, then idle | `no_anemia_result` for 4043 ms, then idle | PASS |
| B-17 | Anemia clip at mobile, DPR 2 (#12, #13) | Plays, then idle; buffer correct | `anemia_result`, then idle (about 4.7 s, including a short pause while auto-scroll moved the mascot off-screen; the mascot pauses off-screen by design); buffer 622×480 | PASS |
| B-18 | 40 navigation cycles across the 4 sections (#9) | Each page loads; active nav marked; no WebGL leak | Dashboard, Manual Entry, Models, History all load with `aria-current=page`; 1 canvas; mascot ready; heap 48.3 MB | PASS |
| B-19 | Dummy still on the Models page (#8) | All 5 models shown | Dummy, LR, DT, RF, Bagging all present | PASS |
| B-20 | Console on a fresh load (dev) (#16) | No React Router warnings; no errors | Only the Tailwind CDN warning (plus Vite/React DevTools info) | PASS |
| B-21 | Responsive 1280 px (#15) | No page overflow; result below Enter in the right column | Mascot at (24,158); Enter at (438,158); Result at (438,350); no overflow on the 4 pages | PASS |
| B-22 | Responsive 1024 px (#15) | Same | Enter at (352,158); Result at (352,402); no overflow | PASS |
| B-23 | Responsive 768 px (#15) | Same | Enter at (328,226); Result at (328,522); no page overflow* | PASS |
| B-24 | Responsive 375 px (#15) | Stacked; no page overflow | Mascot, then Enter, then Result stacked; no page overflow* | PASS |
| B-25 | Production build in the browser (#17) | Dummy absent; works; console clean | 4 options; ANEMIA DETECTED 99.3%; `anemia_result`; 1 API call; console has only the Tailwind warning | PASS |
| B-26 | `npm run build` (#17) | Succeeds | Built in 2.6 s; the existing three.js chunk-size warning only | PASS |
| B-27 | Baseline SHA-256 hashes, before vs after | 33/33 unchanged | 33/33 OK (also 33/33 at the end of the audit, before these fixes) | PASS |
| B-28 | Backend log | No server errors | 0 errors or tracebacks | PASS |

\* On the Models page at 768 and 375 px, some elements extend past the viewport. All of them (42 and 198 elements) are inside the existing `overflow-x-auto` table and chart containers, which scroll horizontally by design. The page itself does not overflow. This is the same as in the audit, and that page was not changed.

**Totals:**
- 28 API regression checks: 28 passed.
- 28 browser and system tests: 28 passed.
- 167 backend unit tests: OK.
- **0 failures.**

---

## 4. Remaining issues and notes
1. **BUG-07, monitor-move case:**
   - What was tested: DPR changes driven by the pane's viewport emulation (B-14 and B-15). Those also change the host size.
   - What could not be tested: a pure DPR change with no size change, such as dragging the window to another monitor. The browser pane cannot emulate it.
   - How it is covered: the `matchMedia` resolution listener. This path was **inspected, not executed in isolation**.
2. **Console on the very first page load:** the first page load after the dev server started logged 4 `net::ERR_CONNECTION_CLOSED` errors. The resource was not identified, and nothing failed visibly: the backend showed as online and the page rendered. The errors did not recur on reload, and they are not related to these fixes. They were most likely an external CDN or font request during start-up (see BUG-01).
3. **Banner title:** when every Hb value is filled in but one is out of range, the banner says "1 field needs attention – Correct the highlighted values." When any Hb field is empty, it keeps the existing "three hemoglobin values are needed" title. Both are the existing banner logic, unchanged.
4. **Audit bugs not in scope, still open:**
   - **BUG-01 (High):** depends on internet CDNs.
   - **BUG-06 (Low):** the error text says "port 8000".
   - ~~**BUG-08 (Low):** the Dashboard's first mount blocks the main thread.~~ Fixed later; see section 6.
   - **BUG-09 (Low):** deleting one History record has no undo.
   - The three.js chunk-size build warning is also unchanged.
5. **Test files:** two backend test files were changed (section 2, BUG-03). The new test and the flag argument are the only changes; no existing assertion was weakened.

## 5. Integrity confirmation
- The **33 baseline SHA-256 hashes** (models, results, processed data, `FEATURE_SCHEMA.md`) were **33/33 OK** after the fixes, identical to before.
- No model artifact, threshold, algorithm, target definition or training code was modified. No model was retrained. No packages were installed. No files were deleted.
- **Files modified (8):**
  - `frontend/src/pages/ManualEntryPage.jsx`
  - `frontend/src/pages/DashboardPage.jsx`
  - `frontend/src/components/mascot/CareMascot.jsx`
  - `frontend/src/main.jsx`
  - `backend/app/main.py`
  - `backend/tests/test_api.py`
  - `backend/tests/test_api_datasets.py`
  - `CARE_BUG_FIX_REPORT.md` (this file)
- `frontend/dist` was rebuilt by `npm run build`.
- All test servers were stopped after testing.

---

## 6. Follow-up: BUG-08, mascot loading blocks the main thread (fixed 2026-12-08)

### 6.1 Original cause (found by inspection, then confirmed by measurement)
The GLB was already downloaded and parsed only once per page load (one shared promise). The blocking came from these points:

1. **`three.js` was on the critical path.** `CareMascot` imported `three.js` statically, so the 531 kB `three` chunk was `modulepreload`ed by `index.html`. It had to be downloaded and evaluated before React could render the Dashboard.
2. **Every mount rebuilt the whole 3D stage synchronously.** Each mount did the following inside one `useEffect`:
   - created a throwaway WebGL context in `webglAvailable()`, which was never released;
   - created a new `WebGLRenderer`, i.e. a new WebGL context;
   - ran the PMREM environment generation;
   - re-uploaded the 2048² normal maps and the 1024² textures;
   - recompiled the physical-material shaders on the first render.

   On the initial load this caused 136–310 ms tasks. Every return to the Dashboard caused one 293–338 ms task, even though the GLB was already parsed.

**Profile of the new build, step by step (production build, 4 runs, `performance.mark`; temporary instrumentation, removed afterwards):**

| Step | Time |
|---|---|
| WebGL context and renderer | 38–121 ms |
| PMREM environment map | about 50 ms |
| Each 2048² normal-map upload | 25–46 ms |
| Shader compile (`compileAsync`) | 26–62 ms |
| First render | about 34 ms |
| GLB parse | about 120–160 ms after the download, asynchronous, with no long task |

### 6.2 Changes
**`frontend/src/components/mascot/MascotController.jsx`:**
- `CareMascot` (and with it `three.js`) is now loaded with `React.lazy(() => import('./CareMascot.jsx'))`.
- The `<Suspense>` fallback is the same preview image (`MASCOT_PREVIEW_URL`) in the same `.care-mascot` / `.care-mascot__fallback` markup, with `data-mascot-status="loading"`.
- After the build, `dist/index.html` no longer preloads `three-*.js`.

**`frontend/src/components/mascot/CareMascot.jsx` (rewritten loader; the clip-switching logic and the markup are unchanged):**
- **One reusable stage.** The renderer, scene, lights, environment map, skinned clone, mixer and actions are built once (`getSharedStage`). Navigating moves the existing canvas into the new slot. The mixer is reset with `stopAllAction()`, and the page's own clip then plays. No new WebGL context, texture upload or shader compile happens on later mounts.
- **The build is split into short tasks.** `yieldToBrowser()` (`requestIdleCallback` with a 120 ms timeout, or `setTimeout` as fallback) runs:
  - before the renderer is created (so the page paints first);
  - before PMREM;
  - after the GLB is parsed;
  - before each texture upload (`renderer.initTexture`, one texture per task);
  - before shader compilation, which uses `renderer.compileAsync` (non-blocking where the browser supports parallel shader compile).
- **The GLB download starts immediately** when the stage build begins, in parallel with renderer and environment preparation. It is still the single shared `loadMascot` promise, so there is still exactly one GLB request per page load.
- **The throwaway WebGL probe (`webglAvailable()`) is removed.** If `new WebGLRenderer()` throws, the mascot falls back to the preview image.
- **Failures.** A failed GLB or WebGL error leads to `status = 'fallback'`. The preview image stays visible, the partly built renderer is disposed (`dispose`, `forceContextLoss`), and the shared promise is reset so the next mount retries.
- **Context loss.** If the browser drops the shared context (`webglcontextlost`), the next mount builds a new stage.
- **Two mascots on screen at once** (not currently the case): the second one gets a private stage that is fully disposed on unmount. At most one long-lived WebGL context exists.
- **Per-mount cleanup.** Unmounting cancels the animation frame, disconnects the ResizeObserver, IntersectionObserver and DPR `matchMedia` listener, stops the mixer and detaches the canvas.
- **Unchanged:** the BUG-07 DPR handling (it is per mount, as before), the reduced-motion still frame, and the `src`/`previewSrc` props.

**The GLB and preview assets are not modified.** The GLB SHA-256 is `5d7fbd5e…f647f` and is identical in `public/` and `dist/`. The files are dated 6 Dec. All 11 clips are loaded from the GLB as before.

**Trade-off:** the single WebGL context (with its about 30 MB of textures in GPU memory) now stays alive for the whole browser session instead of being destroyed and rebuilt on each navigation. This is bounded at one context.

### 6.3 Before-and-after measurements (actually measured)
**Method:**
- The *before* build (copied from `dist` before any change) was served on port 4175. The *after* build was served on 4176. Both used the same backend, browser and machine.
- A harness page on the same origin (the JSON manifest, with no app running) loaded `/` into a 1280×800 iframe. It recorded, on the iframe's timeline:
  - FCP;
  - when the Dashboard heading appeared in the DOM;
  - when the mascot reached `ready`;
  - GLB resource timing;
  - every Long Task (> 50 ms);
  - and, for the SPA remount, the Long Tasks after clicking History → Dashboard.
- 6 runs per build. The values are medians, with the range in brackets.

| Metric (production build) | Before | After | Change |
|---|---|---|---|
| Dashboard heading in the DOM | 257 ms (172–498) | **132 ms** (125–199) | about 49% sooner |
| First Contentful Paint | 304 ms (216–672) | **186 ms** (176–300) | about 39% sooner |
| Longest main-thread task during load | 173 ms (136–310) | **58 ms** (51–87) | −66% |
| Total Blocking Time during load (Σ of task time over 50 ms) | 262 ms (175–485) | **8 ms** (1–67) | −97% |
| Mascot `ready` (3D shown) | 783 ms (594–1233) | 776 ms (736–924) | about the same; the preview image is shown until then |
| GLB requests per page load | 1 | 1 | unchanged |
| GLB download (10.5 MB, localhost) | 101–232 ms | 101–240 ms | unchanged |
| **Return to Dashboard (SPA remount): longest task** | **301 ms** (293–338), every time | **0 ms** (one run: 51 ms) | eliminated |
| Return to Dashboard: mascot ready | 312 ms (300–348) | **32 ms** (26–58) | about 10× faster |
| Canvases after remount | 1 | 1 | — |

**Remaining tasks.** After the fix, the remaining 51–87 ms task occurs at about 15–30 ms into the load. It is the app's own JavaScript evaluation and first React render, which were also present before the fix (58–114 ms tasks at the same point). No mascot step now produces a task over 50 ms in the steady state.

**Dev server (StrictMode), after the fix only:** the longest initial-load task was 117 ms (buffered Long Tasks: 99, 117, 76, 67, 75 ms). The audit's single dev measurement before the fix was 655 ms. That is a different measurement (one dev run, not this harness), so treat this comparison as indicative only. The production table above is the controlled comparison.

### 6.4 Regression tests for BUG-08 (all executed)
| ID | Test | Expected | Actual | Result |
|---|---|---|---|---|
| M-01 | Mascot eventually loads (production, desktop 1280) | `ready`, canvas shown, preview image hidden | `ready`; 1 canvas | PASS |
| M-02 | Anemia result animation (first, cold load) | Preview image while loading, then `anemia_result`, then idle | Preview 501→1171 ms, then `anemia_result` for 4556 ms, then idle (ANEMIA DETECTED 99.3%) | PASS |
| M-03 | No-anemia result animation (reused stage) | `no_anemia_result`, then idle | Ready in 95 ms; `no_anemia_result` for 4051 ms, then idle (NO ANEMIA DETECTED 3.8%) | PASS |
| M-04 | 40 navigation cycles across the 4 pages | Same canvas reused; ≤ 1 canvas; no long tasks; no leak | 10/10 Dashboard visits reused the same canvas and were `ready` in 9–21 ms; at most 1 canvas; 0 long tasks; context not lost; JS heap 39.9 MB at the end | PASS |
| M-05 | No duplicate GLB downloads | 1 request per page load | 1 (production session and dev session) | PASS |
| M-06 | GLB download fails (fetch rejected in the page) | Preview image stays; no crash; page usable | `fallback`; preview image opacity 1; no canvas (renderer disposed); Dashboard rendered; one logged error | PASS |
| M-07 | Retry after failure | The next mount loads the mascot | After navigating away and back: `ready`, canvas shown | PASS |
| M-08 | WebGL unavailable (`getContext('webgl*')` returns null) | Preview image; no crash | `fallback`; preview image visible; no canvas; Dashboard rendered | PASS |
| M-09 | Mobile 375 px, DPR 2 | Mascot shown; buffer = host × DPR; no overflow | `ready`; host 311×240 → buffer 622×480; no overflow (screenshot) | PASS |
| M-10 | Desktop 1280 px rendering | Mascot and layout unchanged | Screenshot: mascot left; Enter and Result right | PASS |
| M-11 | Dev server (React StrictMode double mount) | Works; one context reused | `ready`; same canvas on 5/5 Dashboard visits; at most 1 canvas; 1 GLB request | PASS |
| M-12 | Console (production and dev, normal use) | No errors or WebGL warnings | Only the Tailwind CDN warning (plus Vite/React info in dev). The only errors seen were from the deliberate failure simulations in M-06 and M-08. | PASS |
| M-13 | `npm run build` | Succeeds; `three` not preloaded | Built; `index.html` has no `modulepreload` for `three-*.js`; new 54 kB `CareMascot` chunk; existing three.js chunk-size warning | PASS |
| M-14 | Baseline SHA-256 hashes | 33/33 unchanged | 33/33 OK | PASS |
| M-15 | Backend log during these tests | No errors | 0 errors or tracebacks | PASS |

**Totals:** 15/15 passed. The measurements in 6.3 come from 12 harness page loads (6 before, 6 after), each with a remount, plus 4 profiling runs.

### 6.5 Remaining notes
- The first appearance of the 3D mascot is not faster (about 0.78 s median on localhost), because the build is now split into several tasks. The preview image covers this time, as before. The Dashboard itself appears sooner, and the page stays responsive.
- With WebGL unavailable, the GLB is still downloaded once before the renderer error is known. Previously the throwaway probe context prevented that download. Only this rare case is affected, and the fallback works.
- A pure monitor-move DPR change (BUG-07) is still verified only by inspection; see section 4.

### 6.6 Files modified for BUG-08
- `frontend/src/components/mascot/CareMascot.jsx`
- `frontend/src/components/mascot/MascotController.jsx`
- `CARE_BUG_FIX_REPORT.md` (this section)
- `frontend/dist` was rebuilt.

No packages were installed. The GLB, the preview PNG, the animation manifest, the models and the backend are unchanged.
