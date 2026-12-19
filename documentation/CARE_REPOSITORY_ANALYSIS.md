# CARE — Reference Repository Analysis

**Project:** CARE (Clinical Anemia Risk Evaluation) — postpartum anemia risk prediction
**Repositories analysed:** `reference_projects/early-anemia-detection-main`, `reference_projects/Algometrix-main`
**Date:** 2026-12-05
**Scope:** Analysis only. No files in either repository were modified, executed, installed or merged. The serialized model (`best_anemia_model.pkl`) was inspected statically with `pickletools` byte scanning only — it was **not** unpickled, because unpickling untrusted files executes code.

> Trained on synthetic data – not for clinical use.

> Every finding below cites the source file and line it comes from. Where a README claims something the code does not do, this is called out explicitly as **README ≠ code**.

---

## 1. Executive Summary

| | early-anemia-detection (EAD) | Algometrix |
|---|---|---|
| What it actually is | One 246-line scikit-learn training script for *antenatal* (during-pregnancy) anemia on the Indian NFHS-5 survey | A small, early-stage (v0.0.1) "fit every sklearn model with default-ish params and print a metrics table" helper |
| Code quality | Reasonable, leakage-aware preprocessing via `Pipeline` + `ColumnTransformer` | Several correctness bugs; binary metrics are wrong; tests are broken |
| CARE's 5 algorithms present | Logistic Regression, Random Forest (2 of 5) | All 5 are instantiated (Dummy, LR, DT, RF, Bagging), but with fixed, untuned hyperparameters and no pipeline |
| Reusable for CARE | **Pattern-level**: preprocessing pipeline, stratified CV loop, metrics block, ROC plot, model persistence | **Almost nothing as code**. Only the list of estimator constructors is a useful starting checklist |

**Bottom line:**

1. Neither repository can be used as-is for CARE. Neither has any notion of time points (T0–T3), a postpartum target, a 10.0 g/dL threshold, repeated CV, hyperparameter tuning, confusion-matrix output, false-negative analysis, explainability, or a backend inference API.
2. **EAD is the better foundation** for the training pipeline *structure* (it gets the most important leakage control right: imputation and scaling live inside the CV pipeline). Its dataset-specific code (DHS/NFHS-5 variable decoding) is irrelevant to CARE and must not be reused.
3. **Algometrix should not be used as a dependency.** Its binary classification metrics use `average="micro"`, which makes precision = recall = F1 = accuracy for every model — it cannot measure sensitivity to anemia, which is the single most important number for CARE. Its estimator instances are module-level singletons, it has no scaling, no probabilities, no ROC-AUC, no CV (the `cross_validation.py` file is empty), and its `algorithms`/`metrics`/`cross_validation` arguments are silently ignored.
4. The CARE training pipeline should be **written fresh**, borrowing EAD's pipeline design and Algometrix's estimator list, and adding the CARE-specific components listed in §9.

---

## 2. Repository Structures

### 2.1 early-anemia-detection-main

```
early-anemia-detection-main/
├── .gitignore                         # ignores venv, raw DHS files (*.DTA/*.MAP/...), the cleaned CSV
├── README.md                          # project description, claimed results
├── requirements.txt                   # numpy, pandas, scikit-learn, matplotlib (lower bounds only)
├── anemia_detection_pipeline.py       # THE ENTIRE PROJECT: load → clean → train → evaluate → save (246 lines)
├── anemia_detection_pipeline.pygedit  # 1-line accidental file: the text "gedit anemia_detection_pipeline.py". Not code.
├── models/
│   └── best_anemia_model.pkl          # 258 KB pickled sklearn Pipeline (GradientBoostingClassifier, sklearn 1.9.1)
└── outputs/
    └── model_comparison_roc.png       # ROC curves for the 3 models
```

**Not present although the README lists them:** `IAIR7EFL.DTA`, `IAIR7EFL.MAP`, `india_nfhs5_pregnant_cohort.csv` (gitignored — no data ships with the repo), `outputs/anemia_severity_distribution.png`, `outputs/feature_importance.png`. The latter two are **README ≠ code**: no function in the script produces them.

### 2.2 Algometrix-main

```
Algometrix-main/
├── LICENSE                            # MIT (2023, Rehan Khan)
├── README.md                          # usage docs and example output tables
├── pyproject.toml                     # setuptools build, package "Algometrix" v0.0.1, NO declared dependencies
├── setup.cfg                          # empty (0 bytes)
├── .gitignore                         # .DS_Store, __pycache__
├── __init__.py                        # empty, at repo root (stray)
├── src/Algometrix/
│   ├── __init__.py                    # empty
│   ├── algometrix.py                  # public entry point algometrix(); dispatches to reg / class
│   ├── problem_types.py               # Ptype(): validates "reg" | "class"
│   ├── validation_classification.py  # validation_class(): (broken) argument checking → process()
│   ├── processing_classification.py  # 23 classifiers + fit/predict/metrics loop  ← the only substantive classification code
│   ├── validation_regression.py      # validation_reg(): (broken) argument checking → results()
│   ├── processing_regression.py      # 28 regressors + fit/predict/metrics loop
│   ├── classification_models.py      # dead duplicate of validation_classification (old version, returns None)
│   ├── regression_models.py          # dead duplicate of validation_regression (old version, returns None)
│   ├── evaluation_metrics.py          # contains only "..." — placeholder
│   └── cross_validation.py            # empty (0 lines) — placeholder
└── tests/
    ├── test_*.py (9 files)            # mostly scripts, not assertions; several cannot import (see §4.2)
    ├── Example 1/2/3 *.ipynb          # Colab notebooks (paths /content/...) calling algometrix()
    ├── synthetic_binary.csv           # 59 rows, 2 integer features, binary Class
    ├── Iris.csv                       # 150 rows, includes "Id" column
    └── SalaryData.csv                 # 30 rows, regression
```

---

## 3. Technical Stack

| Aspect | EAD | Algometrix |
|---|---|---|
| Language | Python 3 (README: 3.10+) | Python ≥3.7 (pyproject) |
| ML library | scikit-learn ≥1.3 (`sparse_output=` in `OneHotEncoder` requires ≥1.2) | scikit-learn (version undeclared) |
| Data | pandas ≥2.0, numpy ≥1.24, `pd.read_stata` for `.DTA` | pandas, numpy |
| Plotting | matplotlib (Agg backend) | none |
| Persistence | `pickle` | none |
| Entry point | CLI via `argparse` (`--data-path`, `--export-csv`, `--output-dir`, `--model-dir`) | Library function `algometrix(...)` |
| Packaging | `requirements.txt` | `pyproject.toml` with **no `dependencies`** — `pip install` would not pull in sklearn/pandas |
| Tests | none | 9 files, mostly non-functional (§4.2) |
| Backend / API | none | none |
| Version-compat risk | Saved pickle was produced with **sklearn 1.9.1**; loading under any other version is unsupported | `processing_regression.py:64-65` uses `mean_squared_log_error(..., squared=...)`, a parameter removed in recent scikit-learn — the regression path crashes on current versions |

---

## 4. ML Pipeline Analysis

### 4.1 early-anemia-detection — execution flow

```
main()                                               [line 234]
 └─ load_and_prepare_dhs_data(data_path, export_csv) [line 59]
     ├─ .dta → read only 34 DHS columns (memory-safe); .csv → read_csv
     ├─ filter v213 == 1 (currently pregnant)
     ├─ filter v457 ∈ {1,2,3,4} (has measured Hb category)
     ├─ decode ~32 engineered features from DHS codes
     ├─ target anemia_status = (v457 != 4)          [line 140]   (Hb < 11.0 g/dL, during pregnancy)
     └─ optional CSV export
 └─ train_and_evaluate(df)                           [line 149]
     ├─ X = NUMERIC_FEATURES + CATEGORICAL_FEATURES (excludes Hb columns)
     ├─ if n > 10,000: stratified subsample to 10,000 [line 159-161]
     ├─ stratified 80:20 train/test split             [line 163]
     ├─ ColumnTransformer: num(median impute → StandardScaler), cat(mode impute → OneHot) [line 165]
     ├─ for LR, RF, GB:
     │    ├─ 5-fold StratifiedKFold cross_val_score(roc_auc) on train  [line 182-183]
     │    ├─ fit on full train
     │    └─ test accuracy / precision / recall / F1 / ROC-AUC, ROC curve
     ├─ save ROC figure                               [line 214]
     ├─ pick best model by **test** ROC-AUC           [line 222]
     ├─ print classification_report for best
     └─ pickle.dump(best pipeline)                    [line 231]
```

### 4.2 Algometrix — execution flow

```
algometrix(X_train, X_test, y_train, y_test, prob_type, classification_type, algorithms, metrics, cross_validation)
 │   NOTE: `metrics` and `cross_validation` are accepted and never used (algometrix.py:8-21)
 └─ algorithm_selection → Ptype(prob_type)
     ├─ "class" → validation_class(...) → process(..., classification_type)
     │            └─ "binary"     → results_binary     ─┐ loop over ALL 23 module-level estimators:
     │               "multiclass" → results_multiclass ─┘ fit(X_train) → predict(X_test) → 6 metrics → DataFrame
     │               anything else (e.g. "multi")  → returns None silently
     └─ "reg"   → validation_reg(...) → results(...) (28 regressors, 8 metrics)
```

**Defects found by reading the source:**

| # | Location | Defect | Impact on CARE |
|---|---|---|---|
| A1 | `processing_classification.py:175-178` | Binary metrics use `average="micro"`. For a binary problem, micro-averaged precision, recall and F1 all equal accuracy. The README's own output table shows identical numbers in all four columns. | **Fatal.** Positive-class recall (sensitivity to anemia) is never computed. |
| A2 | `processing_classification.py:65-89` | Estimators are created once at import time and `.fit()` mutates them in place; repeated calls reuse the same objects. | Non-reproducible state, unsafe in a server process. |
| A3 | `validation_classification.py:14-28` | Validation logic is unreachable after `raise`; references an undefined name `models`; `algorithms=[...]` list is ignored — all 23 models always run. | Cannot restrict to CARE's 5 models. |
| A4 | `validation_classification.py` vs `processing_classification.py:223` | Validation accepts `"multi"` but `process()` expects `"multiclass"`; `"multi"` returns `None`. | API inconsistency. |
| A5 | whole package | No scaling, no imputation, no encoding, no pipeline. `MultinomialNB` raises on negative inputs, so passing standardized data crashes the whole loop. | Cannot be fed CARE's preprocessed data safely. |
| A6 | whole package | No `predict_proba`, no ROC-AUC, no confusion matrix, no CV (`cross_validation.py` is empty), no tuning, no saving. | Missing every evaluation component CARE needs beyond accuracy. |
| A7 | `processing_classification.py:114` | Dummy key misspelled `"DummyClassifer"`; does not match `models` list entry `"DummyClassifier"`. | Cosmetic, but breaks name-based selection. |
| A8 | `processing_classification.py:118-181` | `train_classifier_binary` and `train_classifier_multiclass` are byte-for-byte identical. | Duplicate code. |
| A9 | `tests/test_validation_classification.py` | Imports `validation` from `validation_classification`, which defines only `validation_class` → ImportError. Other tests `sys.path.append` the repo root and `from algometrix import algometrix`, which does not exist there. Test files contain no assertions on results. | Test suite provides no assurance. |
| A10 | `tests/Example 2`, `Iris.csv` | Multiclass example keeps the `Id` column as a feature; Iris rows are sorted by class, so `Id` encodes the label. The "1.000" accuracies in the README are partly leakage. | Demonstrates the package does no leakage checking. |
| A11 | `processing_regression.py:64-65` | `squared=` argument removed from sklearn's `mean_squared_log_error`. | Regression path crashes on modern sklearn (irrelevant to CARE). |

### 4.3 Stage-by-stage comparison

| Stage | EAD (with evidence) | Algometrix | CARE needs |
|---|---|---|---|
| Data loading | ✅ `.dta` (column-subset) or `.csv` (`load_and_prepare_dhs_data`, l.59-71) | ❌ caller must load & split | CSV/Excel loader for CARE's T0–T3 dataset |
| Data cleaning | ✅ DHS sentinel codes → NaN (`_clean_dhs_num`, l.53), unit rescaling (/10, /100) | ❌ | Lab-value plausibility checks, unit normalization |
| Missing values | ✅ `SimpleImputer` median (num) / most_frequent (cat) **inside** pipeline (l.165-168); plus some deterministic `fillna` defaults during decoding | ❌ | Same pattern; plus a missingness report per time point |
| Duplicate removal | ❌ none | ❌ none | Must be added (by patient ID) |
| Outlier handling | ⚠️ only sentinel-code removal; no range/IQR checks | ❌ | Clinical range validation (e.g., Hb 3–20 g/dL) |
| Feature engineering | ✅ trimester from gestational month, primigravida flag, imputed age-at-first-birth from current age (l.92-95), category mapping | ❌ | Hb deltas/slopes across T0→T2, ferritin/MCV derived flags, etc. |
| Feature selection | ❌ manual lists only | ❌ | Leakage-safe selection (T3 exclusion is mandatory, not statistical) |
| Encoding | ✅ `OneHotEncoder(handle_unknown="ignore")` | ❌ | Reuse pattern |
| Scaling | ✅ `StandardScaler` in pipeline (applied for all models, harmless for trees) | ❌ | Reuse pattern; scale only where it matters (LR) |
| Train-test split | ✅ stratified, **80:20**, `random_state=42` (l.163); pre-subsamples to 10,000 rows | ❌ caller's job | **75:25** stratified |
| Cross-validation | ✅ 5-fold `StratifiedKFold`, single repeat, ROC-AUC only, on train only (l.182-183) | ❌ placeholder file | **RepeatedStratifiedKFold**, multi-metric |
| Hyperparameter tuning | ❌ hand-set constants (l.171-173) | ❌ hand-set constants | `GridSearchCV`/`RandomizedSearchCV` with repeated stratified CV, recall/F2/ROC-AUC-aware refit |
| Model training | ✅ `Pipeline([preprocessor, classifier]).fit` | ⚠️ bare `.fit` on raw arrays | Pipeline per algorithm |
| Prediction | ✅ `predict` + `predict_proba[:,1]` | ⚠️ `predict` only | `predict_proba` + tuned threshold |
| Evaluation | ✅ accuracy, precision, recall, F1, ROC-AUC (binary-correct), ROC plot, `classification_report` | ❌ micro-averaged (wrong for binary); Jaccard, MCC | Accuracy, precision, recall, F1, ROC-AUC, confusion matrix, FN analysis |
| Confusion matrix | ❌ `confusion_matrix` **imported but never called** (l.18) | ❌ | Required per model |
| Feature importance | ❌ **README ≠ code** — README shows a top-10 list; script has no code for it | ❌ | Required (+ explainability) |
| Model saving | ✅ `pickle.dump` of best pipeline only (l.231) | ❌ | Save **all five** pipelines + metadata (`joblib`, version, features, threshold) |
| Model loading | ❌ no loading/inference code | ❌ | Backend inference service |

### 4.4 Methodological issues in EAD worth not repeating

1. **Test set used for model selection** (l.222): the "best" model is chosen by test ROC-AUC, so the reported test score is optimistically biased. CARE should select on CV results and touch the test set once.
2. **Shared preprocessor object** (l.165, l.180): the same `ColumnTransformer` instance is placed in every `Pipeline`; `pipe.fit` refits it in place. Works only because all models are fit on the same `X_train`; any change (e.g., different feature sets) silently corrupts earlier pipelines. CARE should `clone()` per model.
3. **Arbitrary subsampling to 10,000 rows** (l.159-161) — discards data; unnecessary for CARE-sized clinical datasets.
4. **Fragile fallbacks**: `preg.get("v228", 0)` (l.121 and similar) returns a scalar `0` when the column is missing, which `_clean_dhs_num` cannot `.replace()` on — the "graceful" fallback would crash.
5. **Default 0.5 threshold** with no threshold analysis, despite the README positioning the model as a screening tool.
6. Target is **antenatal Hb < 11.0 g/dL** at a single cross-sectional visit — a different clinical question from CARE's postpartum Hb < 10.0 g/dL at T3.

---

## 5. The Five CARE Algorithms

| Algorithm | EAD | Algometrix |
|---|---|---|
| Dummy Classifier | ❌ not present | ✅ `processing_classification.py:89` |
| Logistic Regression | ✅ `anemia_detection_pipeline.py:171` | ✅ `processing_classification.py:71` |
| Decision Tree | ❌ not present | ✅ `processing_classification.py:70` |
| Random Forest | ✅ `anemia_detection_pipeline.py:172` | ✅ `processing_classification.py:72` |
| Bagging Classifier | ❌ not present | ✅ `processing_classification.py:74` |

(EAD's third model, `GradientBoostingClassifier`, and Algometrix's other 18 classifiers are **out of scope** for CARE and must not be carried over. Note the saved EAD pickle is a Gradient Boosting pipeline — it is not one of CARE's five models.)

### 5.1 Dummy Classifier
- **File:** Algometrix `src/Algometrix/processing_classification.py:89`
- **Library:** `sklearn.dummy.DummyClassifier`
- **Hyperparameters:** `strategy="most_frequent"`
- **Training:** `clf.fit(X_train, y_train)` in `train_classifier_binary` (l.170-171), raw features, no pipeline
- **Prediction:** `clf.predict(X_test)` only
- **Evaluation:** accuracy + micro-averaged P/R/F1 (incorrect for binary — see A1), Jaccard, MCC
- **Reusable?** Constructor only. For CARE, `most_frequent` gives recall = 0 for the anemia class and ROC-AUC = 0.5 — correct as a floor. Also report `strategy="stratified"` (or `"prior"`) so the baseline has a meaningful ROC-AUC/precision reference. No tuning needed.

### 5.2 Logistic Regression
- **Files:**
  - EAD `anemia_detection_pipeline.py:171` — `LogisticRegression(C=0.4, class_weight="balanced", max_iter=1000, random_state=42)` inside `Pipeline([ColumnTransformer, clf])`
  - Algometrix `processing_classification.py:71` — `LogisticRegression(solver="liblinear", penalty="l1")`, unscaled data
- **Library:** `sklearn.linear_model.LogisticRegression`
- **Training:** EAD — 5-fold stratified CV (ROC-AUC) then fit on train. Algometrix — bare fit.
- **Prediction:** EAD — `predict` + `predict_proba`. Algometrix — `predict`.
- **Evaluation:** EAD — accuracy, precision, recall, F1, ROC-AUC (binary-correct). Algometrix — wrong (A1).
- **Reusable?** **EAD's version as the pattern** (scaled pipeline, `class_weight="balanced"`, `max_iter=1000`). Replace fixed `C=0.4` with a grid over `C` (log-spaced), `penalty ∈ {l1, l2}` with `solver="liblinear"` or `"saga"`, `class_weight ∈ {None, "balanced"}`. Algometrix's L1/liblinear choice is a useful grid entry, not a default (unscaled L1 is ill-posed).

### 5.3 Decision Tree
- **File:** Algometrix `processing_classification.py:70` — `DecisionTreeClassifier(max_depth=5)` (no `random_state` → non-deterministic tie-breaking)
- **Library:** `sklearn.tree.DecisionTreeClassifier`
- **Training / Prediction / Evaluation:** as Dummy (bare fit, `predict`, wrong binary metrics)
- **Reusable?** Constructor only. CARE needs `random_state`, a tuning grid (`max_depth`, `min_samples_leaf`, `min_samples_split`, `criterion`, `class_weight`, optionally `ccp_alpha`), and `predict_proba`. A shallow tuned tree is also CARE's most directly interpretable model (exportable rules via `export_text`).

### 5.4 Random Forest
- **Files:**
  - EAD `anemia_detection_pipeline.py:172` — `n_estimators=150, max_depth=8, min_samples_leaf=5, class_weight="balanced", n_jobs=-1, random_state=42`, in pipeline
  - Algometrix `processing_classification.py:72` — `n_estimators=50, random_state=42`, bare
- **Library:** `sklearn.ensemble.RandomForestClassifier`
- **Training / Prediction / Evaluation:** as for LR in each repo.
- **Reusable?** **EAD's configuration is the better starting point** (depth-limited, leaf-regularized, class-balanced). Convert the constants into a grid (`n_estimators`, `max_depth`, `min_samples_leaf`, `max_features`, `class_weight ∈ {None, balanced, balanced_subsample}`). Feature importance via `feature_importances_` and permutation importance must be added — EAD does not implement it despite the README.

### 5.5 Bagging Classifier
- **File:** Algometrix `processing_classification.py:74` — `BaggingClassifier(n_estimators=50, random_state=42)` (default base estimator = DecisionTree)
- **Library:** `sklearn.ensemble.BaggingClassifier`
- **Training / Prediction / Evaluation:** as Dummy.
- **Reusable?** Constructor only. CARE needs an explicit `estimator=DecisionTreeClassifier(random_state=...)` (keyword is `estimator` in sklearn ≥1.2; `base_estimator` is removed), and tuning of `n_estimators`, `max_samples`, `max_features`, `bootstrap`, and base-tree depth. `BaggingClassifier` has no `class_weight`; imbalance must be handled via the base tree's `class_weight` or threshold tuning. No native `feature_importances_` → use permutation importance / SHAP.

---

## 6. Repository Comparison

| Feature | early-anemia-detection | Algometrix | Better implementation | Reusable components |
|---|---|---|---|---|
| Domain | Antenatal anemia, NFHS-5 survey | Generic, no domain | EAD (closer domain) | Clinical framing only |
| Data loading | DHS `.dta`/CSV loader | None | EAD | Pattern of a single loader function returning a clean DataFrame; DHS code is **not** reusable |
| Cleaning / missing values | Sentinel → NaN; imputers in pipeline | None | EAD | `SimpleImputer` inside `ColumnTransformer` |
| Encoding / scaling | `OneHotEncoder` + `StandardScaler` in `ColumnTransformer` | None | EAD | Whole `ColumnTransformer` pattern (l.165-168) |
| Split | Stratified 80:20 | Caller's job | EAD | Change to 75:25 |
| CV | 5-fold stratified, ROC-AUC only | Empty placeholder | EAD | Upgrade to `RepeatedStratifiedKFold` + multi-metric `cross_validate` |
| Tuning | None | None | — | Build from scratch |
| Algorithms (CARE 5) | LR, RF | Dummy, LR, DT, RF, Bagging | Algometrix for coverage; EAD for configuration quality | Algometrix constructor list as a checklist; EAD's LR/RF params as grid centres |
| Binary metrics | Correct (positive-class P/R/F1, ROC-AUC) | **Incorrect** (micro-average) | EAD | EAD metrics block (l.186-197) |
| Probabilities / ROC | `predict_proba`, ROC curve plot | None | EAD | ROC plotting block (l.199-215) |
| Confusion matrix | Imported, unused | None | — | Build |
| Feature importance | README only | None | — | Build |
| Model persistence | `pickle` best model only | None | EAD (only one) | Replace with `joblib` + metadata, save all five |
| Inference | None | None | — | Build (backend) |
| Tests | None | Broken | — | Build |
| Packaging | requirements.txt | pyproject without deps | EAD | — |

### 6.1 Duplicate functionality
- **Across repos:** both implement "train several classifiers and tabulate metrics" (EAD `train_and_evaluate` vs Algometrix `results_binary`). EAD's is correct; Algometrix's is not.
- **Across repos:** LR and RF are defined in both with different hyperparameters.
- **Within Algometrix:** `classification_models.py` ≡ old `validation_classification.py`; `regression_models.py` ≡ old `validation_regression.py`; `train_classifier_binary` ≡ `train_classifier_multiclass`; `results_binary` ≡ `results_multiclass`.
- **Within EAD:** `anemia_detection_pipeline.pygedit` is an accidental editor-command file.

### 6.2 Incompatible implementations
- **Input contract:** EAD expects a raw DataFrame with named columns and does its own preprocessing; Algometrix expects pre-split, already-numeric arrays and does none. They cannot be chained without a translation layer — and Algometrix would then crash on `MultinomialNB` with standardized (negative) values.
- **Metric semantics:** EAD precision/recall are for class 1; Algometrix's are micro-averaged. Numbers from the two are not comparable.
- **Hyperparameters:** LR (C=0.4, balanced, lbfgs vs. L1/liblinear, unbalanced) and RF (150 trees, depth 8, balanced vs. 50 trees, unbounded, unbalanced) differ.
- **State model:** EAD builds estimators per call; Algometrix uses global singletons.
- **Threshold / target:** EAD's target is Hb < 11.0 g/dL during pregnancy; CARE's is postpartum Hb < 10.0 g/dL at T3.
- **Saved artefact:** EAD's pickle (sklearn 1.9.1, Gradient Boosting, NFHS-5 feature schema) is incompatible with CARE's features and algorithm set.

---

## 7. CARE Compatibility Analysis

| CARE requirement | EAD | Algometrix | Verdict |
|---|---|---|---|
| Predict postpartum anemia risk | ❌ antenatal, cross-sectional | ❌ generic | Build |
| T0–T2 inputs | ❌ no time-point concept; single interview | ❌ | Build a feature registry tagged by time point |
| Target from T3 Hb | ❌ target from v457 at interview | ❌ | Build |
| Anemia = Hb < 10.0 g/dL | ❌ uses < 11.0 (WHO pregnancy cutoff via v457 category) | ❌ | Build: `target = (hb_T3 < 10.0).astype(int)` |
| Never use T3 as input | ⚠️ EAD *does* exclude its Hb columns (`hemoglobin_adj_g_dl`, `anemia_severity_label`) from `X` by using explicit feature lists — good pattern | ❌ no concept | Reuse the explicit-allow-list pattern; add an assertion that no `T3`-tagged column enters `X` |
| Prevent data leakage | ✅ imputation/scaling/encoding inside CV pipeline; ⚠️ model selection on test set | ❌ no pipeline; example leaks via `Id` | Reuse EAD pipeline; fix selection; add duplicate-patient checks |
| Evaluate all five algorithms | 2 of 5 | 5 of 5 (+18 others), untuned, wrong metrics | Build a 5-model registry |
| 75:25 split | 80:20 | — | Modify |
| Repeated stratified CV | single 5-fold | none | Modify/Build |
| Hyperparameter tuning | none | none | Build |
| Accuracy, precision, recall, F1, ROC-AUC | ✅ all five, correct | ⚠️ accuracy only is meaningful; no ROC-AUC | Reuse EAD metrics |
| Confusion matrices | ❌ (imported, unused) | ❌ | Build |
| False-negative analysis | ❌ | ❌ | Build |
| Feature importance / explainability | ❌ (README only) | ❌ | Build |
| Save models for backend inference | ⚠️ pickle of one model, no metadata, no loader | ❌ | Rewrite |

---

## 8. Reusable Components

**Reuse as a pattern (re-type, adapted — do not copy files):**

| From | Component | Lines | Adaptation for CARE |
|---|---|---|---|
| EAD | Explicit `NUMERIC_FEATURES` / `CATEGORICAL_FEATURES` allow-lists | l.34-49 | Replace with CARE T0–T2 feature registry; add time-point tag per feature |
| EAD | `ColumnTransformer` (median impute + scale; mode impute + one-hot `handle_unknown="ignore"`) | l.165-168 | Build via a factory function so each model gets a fresh `clone` |
| EAD | `Pipeline([("preprocessor", ...), ("classifier", ...)])` per model | l.180 | Same, inside a search object |
| EAD | Stratified `train_test_split` with fixed seed | l.163 | `test_size=0.25` |
| EAD | Binary-correct metrics block (accuracy, precision, recall, F1, ROC-AUC on `predict_proba[:,1]`) | l.186-197 | Add `confusion_matrix`, specificity, NPV, F2, Brier, PR-AUC |
| EAD | ROC-curve overlay plot | l.199-215 | Keep; add PR curve and confusion-matrix plots |
| EAD | `_clean_dhs_num` *idea* (sentinel → NaN) | l.53-57 | Generalize to CARE's lab missing-codes if any |
| EAD | LR & RF hyperparameter values | l.171-172 | Use as grid centres |
| Algometrix | Constructor list for Dummy/LR/DT/RF/Bagging | l.70-74, l.89 | Checklist only; rewrite with `random_state`, explicit base estimator, grids |

**Do not reuse:**
- All of EAD's DHS/NFHS-5-specific decoding (`DHS_CORE_COLS`, `load_and_prepare_dhs_data` body), the 10,000-row subsampling, test-set-based model selection, the bare-`pickle` saving, and the saved `best_anemia_model.pkl`.
- Algometrix as a package dependency; its `algometrix()` API, validation modules, metric functions (micro-averaged), regression modules, tests and example datasets.
- `anemia_detection_pipeline.pygedit`.

---

## 9. Missing Components (must be developed from scratch)

1. **CARE dataset loader & schema validation** — the `C:\CARE\dataset` folder is currently empty; column names, units, IDs and the T0–T3 layout are unknown and must be defined first.
2. **Time-point feature registry** — every column tagged `T0 | T1 | T2 | T3 | static`; `X` is built only from allowed tags; a hard assertion fails training if any T3-derived column (including derived/delta features) leaks in.
3. **Target builder** — `anemia_T3 = hb_T3 < 10.0`; rows with missing `hb_T3` dropped (not imputed); class-balance report.
4. **Data-quality layer** — duplicate removal by patient ID (and check that one patient never spans train and test), clinical range checks / outlier flagging, unit harmonization, missingness report.
5. **Leakage-safe feature engineering** (inside the pipeline where it is data-dependent) — e.g., Hb change T0→T2, minimum antenatal Hb.
6. **Model registry for exactly five algorithms** with parameter grids.
7. **Tuning** — `GridSearchCV`/`RandomizedSearchCV` over `RepeatedStratifiedKFold` (e.g., 5 folds × 3–5 repeats) on the 75% train split only, multi-metric scoring, refit on a recall-sensitive metric (e.g., F2 or ROC-AUC with a recall floor — decision to be made).
8. **Repeated-CV reporting** — mean ± SD for accuracy, precision, recall, F1, ROC-AUC per model.
9. **Held-out test evaluation** — single use; confusion matrix per model (counts + normalized); ROC and PR curves.
10. **False-negative analysis** — list of FN cases with feature values, probability distribution of FNs vs TPs, threshold sweep (recall/precision/specificity vs threshold), chosen operating threshold selected on CV out-of-fold probabilities, not on test.
11. **Explainability** — LR coefficients (standardized, odds ratios); DT rules (`export_text`) and plot; RF/Bagging permutation importance (on test or OOF); optionally SHAP (`TreeExplainer` for RF/DT, `LinearExplainer` for LR) — a new dependency to confirm.
12. **Model persistence** — `joblib` dump of each of the five fitted pipelines plus a JSON metadata file (sklearn version, feature list and order, threshold, training date, CV/test metrics, data hash).
13. **Backend inference service** — loader that validates input schema against the stored feature list, rejects T3 fields, returns probability + risk class + top contributing features. (The `backend/` folder is currently empty.)
14. **Tests** — leakage assertion test, target-threshold test, schema test, reproducibility test (fixed seeds), inference round-trip test.
15. **Pinned environment** — exact `scikit-learn` version pinned so saved models load in the backend.

---

## 10. Recommended Integration Architecture

```
C:\CARE\
├── dataset/                      raw + processed data (raw never modified)
├── backend/
│   ├── care_ml/
│   │   ├── config.py             seeds, paths, HB_THRESHOLD = 10.0, TEST_SIZE = 0.25, CV repeats
│   │   ├── schema.py             feature registry with time-point tags; T3 deny-list; validators
│   │   ├── data.py               load → validate → dedupe → range checks → build target from T3
│   │   ├── features.py           leakage-safe derived features (sklearn transformers)
│   │   ├── preprocessing.py      ColumnTransformer factory   ← pattern from EAD l.165-168
│   │   ├── models.py             the 5 estimators + param grids ← constructors from Algometrix, params from EAD
│   │   ├── tuning.py             RepeatedStratifiedKFold + GridSearchCV per model
│   │   ├── evaluation.py         metrics, confusion matrices, ROC/PR  ← metrics/ROC pattern from EAD l.186-215
│   │   ├── error_analysis.py     false-negative analysis, threshold sweep
│   │   ├── explain.py            coefficients, tree rules, permutation importance, (SHAP)
│   │   ├── persistence.py        joblib + metadata JSON
│   │   └── train.py              CLI orchestrator (argparse, as in EAD main())
│   ├── models/                   five saved pipelines + metadata
│   ├── reports/                  metrics tables, plots, FN reports
│   ├── api/                      inference service (loads from models/)
│   └── tests/
├── frontend/
└── documentation/
```

**Data flow:**

```
raw CARE data
  → schema validation (reject unknown/T3 columns from X)
  → dedupe by patient, range checks
  → target y = 1[Hb_T3 < 10.0]  (then T3 columns dropped)
  → stratified 75:25 split  (patient-level, seed fixed)
  → [train 75%] for each of 5 models:
        Pipeline(clone(preprocessor), estimator)
        GridSearchCV(cv = RepeatedStratifiedKFold) → best params, CV mean ± SD
        OOF probabilities → threshold choice
  → [test 25%] evaluate each tuned model once: metrics, confusion matrix, ROC/PR, FN analysis
  → explainability per model
  → save all five pipelines + metadata
  → backend loads the selected model for inference
```

---

## 11. Risks and Technical Challenges

| Risk | Detail | Mitigation |
|---|---|---|
| **Dataset unknown** | `dataset/` is empty; the size, class balance, missingness and exact T0–T3 columns are unknown. All design choices above are provisional. | Inspect the dataset before writing code; write `schema.py` first. |
| **Temporal leakage** | T3 measurements, or features derived after delivery (e.g., postpartum transfusion, delivery blood loss if recorded at T3), entering `X`. | Time-tagged registry + automated test; manual clinical review of every column's time of availability. |
| **Patient-level leakage** | Repeated rows per patient (one row per visit) split across train/test. | Reshape to one row per pregnancy; group-aware split if needed. |
| **Class imbalance** | Postpartum Hb < 10.0 is likely a minority class; accuracy will be misleading (Dummy may score high). | Stratification, `class_weight`, recall-aware refit metric, threshold tuning, always report Dummy baseline. |
| **Small sample** | Clinical cohorts are often a few hundred rows; 25% test set → wide confidence intervals; repeated CV + large grids → overfitting to CV. | Keep grids modest; report CIs (bootstrap on test); prefer repeated CV estimates for model comparison. |
| **Threshold selection bias** | Choosing the threshold on the test set (as EAD chose the model on the test set). | Choose on OOF predictions from training CV. |
| **Bagging explainability** | No `feature_importances_`, no `class_weight`. | Permutation importance; class weight on the base tree. |
| **Model portability** | Pickles are tied to sklearn version (EAD's artefact is 1.9.1); pickles execute code when loaded. | Pin sklearn; store version in metadata and check at load; only load artefacts CARE itself produced. |
| **Clinical threshold mismatch** | Reference repo uses 11.0 g/dL (pregnancy); CARE uses 10.0 g/dL postpartum. Copying EAD logic risks importing the wrong cutoff. | Single `HB_THRESHOLD` constant, unit test. |
| **Unit inconsistency** | Hb in g/dL vs g/L (EAD itself rescales by /10). | Unit validation in `data.py`. |
| **Over-trusting READMEs** | Both READMEs claim functionality the code does not have (feature importance in EAD; CV, metric selection and algorithm selection in Algometrix). | Rely on code + tests only. |

---

## 12. Recommended Implementation Sequence

1. **Dataset discovery** — load the CARE dataset read-only; document columns, units, time point of each column, IDs, missingness, class balance at Hb_T3 < 10.0.
2. **Schema & config** — `config.py`, `schema.py` with the time-point registry and T3 deny-list; unit tests for leakage and threshold.
3. **Data layer** — loader, dedupe, range checks, target construction, T3 removal.
4. **Split** — stratified 75:25, seeded; persist split indices for reproducibility.
5. **Preprocessing factory** — EAD-style `ColumnTransformer`, cloned per model.
6. **Model registry** — Dummy, LR, DT, RF, Bagging with grids.
7. **Tuning** — `RepeatedStratifiedKFold` + `GridSearchCV` per model on train only; record CV mean ± SD for all five metrics.
8. **Threshold selection** — from OOF probabilities, per model.
9. **Test evaluation** — metrics table, confusion matrices, ROC/PR curves for all five.
10. **False-negative analysis** — FN case review, threshold sweep, comparison across models.
11. **Explainability** — coefficients/odds ratios, tree rules, permutation importance (+ optional SHAP).
12. **Persistence** — joblib + metadata for all five; choose the deployment model with documented justification.
13. **Backend inference** — schema-validated prediction endpoint; reject T3 inputs.
14. **Tests & documentation** — end-to-end reproducibility test; methods write-up.
