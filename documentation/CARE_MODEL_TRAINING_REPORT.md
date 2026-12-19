# CARE – Model Training Report (Phase 4)

> **Trained on synthetic data – not for clinical use.**

All numbers below were copied from `backend/results/training_summary.json`. That file is produced by `python -m care_ml.train` (run on 2026-12-05). Nothing in this report uses the test set.

## 1. Setup

| Item | Value |
|---|---|
| Target | `postpartum_anemia_target` = postpartum Hb **< 10.0 g/dL**. The target is unchanged from Phase 3. |
| Prediction time | Scenario B: after Consultation 6 (34–36 weeks), before delivery |
| Inputs | The 77 approved features (36 numeric, 37 binary, 4 categorical), which become 89 columns after preprocessing |
| Training data | `backend/data/processed/train.csv`: 3,750 patients, 742 anemic (19.8 %) |
| Test data | `backend/data/processed/test.csv`: 1,250 patients. **It is never read by `train.py`, and a unit test checks this.** |
| Pipeline | `Pipeline([preprocess (ColumnTransformer: impute / scale / one-hot), classifier])`. The whole pipeline is refitted inside every fold, so no preprocessing statistic ever sees validation or test rows. |
| Cross-validation | `RepeatedStratifiedKFold(n_splits=5, n_repeats=5, random_state=42)`, giving 25 folds |
| Tuning | `GridSearchCV(scoring="roc_auc", refit=True)` on the training split only |
| Seeds | 42 everywhere: split, CV and every estimator |
| Software | Python 3.13.7, scikit-learn 1.9.1, pandas 3.1.0, numpy 2.5.4, joblib 1.6.0 |

## 2. Algorithms and grids (exactly five)

| Key | Classifier | Grid searched | Candidates |
|---|---|---|---|
| `dummy` | `DummyClassifier` | strategy ∈ {prior} | 1 |
| `logistic_regression` | `LogisticRegression(solver=liblinear)`, numeric inputs standardised | C ∈ {0.001, 0.01, 0.1, 1, 10} × l1_ratio ∈ {0 (L2), 1 (L1)} × class_weight ∈ {None, balanced} | 20 |
| `decision_tree` | `DecisionTreeClassifier` | max_depth ∈ {3, 4, 5, 6, 8} × min_samples_leaf ∈ {5, 20, 50} × class_weight ∈ {None, balanced} | 30 |
| `random_forest` | `RandomForestClassifier(n_estimators=200, max_features=sqrt)` | max_depth ∈ {None, 10} × min_samples_leaf ∈ {1, 5, 20} × class_weight ∈ {None, balanced_subsample} | 12 |
| `bagging` | `BaggingClassifier(DecisionTree, n_estimators=50)` | max_samples ∈ {0.5, 1.0} × max_features ∈ {0.5, 1.0} × tree max_depth ∈ {None, 8} | 8 |

The **Dummy** grid holds a single setting: `prior` always predicts the training prevalence. An earlier run also offered `stratified` (random guessing). ROC-AUC "selected" it only because of noise (0.503 against 0.500), so it was removed to keep the baseline deterministic.

## 3. Threshold selection (identical for all five models)

1. **Out-of-fold (OOF) probabilities.** For the selected hyperparameters, each training patient is predicted only by models that did not see that patient. This is done across the same 5×5 CV. The 5 repeats are averaged, giving one OOF probability per patient.
2. **Threshold choice.** The **highest** threshold *t* with OOF recall(p ≥ *t*) ≥ **0.90** is chosen, which keeps precision as high as possible while meeting the recall target.
3. **Unreachable target.** If 0.90 cannot be reached, the threshold with the highest attainable recall is stored, with `target_met=false`. This did not happen for any model.
4. **No test labels.** Test labels are never used. A unit test re-derives every stored threshold from `results/oof_predictions_train.csv`.

## 4. Results (training data only)

| Model | CV ROC-AUC (mean ± SD, 25 folds) | Best hyperparameters | Operating threshold | OOF recall | OOF precision | OOF F2 | Target met | Time (s) |
|---|---|---|---|---|---|---|---|---|
| Dummy Classifier | 0.5000 ± 0.0000 | `strategy=prior` | 0.1978 | 0.918 | 0.197 | 0.531 | yes* | 21.7 |
| **Logistic Regression** | **0.9141 ± 0.0115** | `C=0.01`, `class_weight=balanced`, `l1_ratio=1.0` (L1) | 0.5296 | 0.900 | 0.499 | **0.776** | yes | 71.0 |
| Decision Tree | 0.9063 ± 0.0125 | `class_weight=balanced`, `max_depth=3`, `min_samples_leaf=50` | 0.5094 | 0.900 | 0.493 | 0.773 | yes | 28.6 |
| Random Forest | 0.9098 ± 0.0124 | `class_weight=None`, `max_depth=10`, `min_samples_leaf=20` | 0.1647 | 0.900 | 0.485 | 0.769 | yes | 120.9 |
| Bagging Classifier | 0.9055 ± 0.0128 | `estimator__max_depth=8`, `max_features=0.5`, `max_samples=1.0` | 0.1778 | 0.900 | 0.482 | 0.767 | yes | 119.4 |

\* Dummy probabilities are almost constant (≈0.198 everywhere). Its "operating threshold" therefore flags every patient: recall ≈ 1 and precision equal to the prevalence. At 0.50 it flags nobody. This is the expected chance-level baseline.

**OOF results at the default 0.50 threshold** (for comparison):

| Model | OOF ROC-AUC (pooled) | Recall @0.5 | Precision @0.5 |
|---|---|---|---|
| Dummy | 0.502 | 0.000 | 0.000 |
| Logistic Regression | 0.914 | 0.919 | 0.481 |
| Decision Tree | 0.905 | 0.907 | 0.491 |
| Random Forest | 0.910 | 0.534 | 0.710 |
| Bagging | 0.907 | 0.526 | 0.700 |

The two models trained with `class_weight=balanced` (LR and DT) already reach about 0.90 recall at 0.50. Random Forest and Bagging are unweighted, so their probabilities are calibrated to the 20 % prevalence and they need a low threshold (about 0.17) to reach the same recall. This is why the stored operating threshold is used rather than 0.50.

## 5. Model recommendation (decided before looking at the test set)

The rule, which uses training CV only:

1. Pick the highest mean CV ROC-AUC, excluding Dummy.
2. Treat models within 1 standard error (SD/√25 = 0.0023) as equivalent.
3. Tie-break first on the highest OOF F2 at the operating threshold, then on simplicity (LR, then DT, then RF, then Bagging).

**Result: Logistic Regression.** Its CV ROC-AUC is 0.9141. The next best, Random Forest at 0.9098, is 0.0043 lower, which is more than 1 SE, so no tie-break was needed. LR also has the best OOF F2 (0.776), and it is the simplest and most interpretable model (sparse L1 coefficients). The test set did not influence this choice.

## 6. Saved artefacts (FastAPI-ready)

`backend/models/` contains:

- **Pipelines:** `{key}.joblib` holds the full fitted Pipeline (preprocessing + classifier) for each of the 5 models. Input is a DataFrame with the 77 `MODEL_FEATURES`; output is `predict_proba`.
- **Per-model metadata:** `{key}_metadata.json` holds:
  - best hyperparameters, CV ROC-AUC mean/SD and the operating threshold with its OOF metrics;
  - `threshold_source`, the training rows and a SHA-256 of the training patient ids;
  - the input feature list, library versions and the disclaimer.
- **Model index:** `model_index.json` lists the five models, their thresholds and the recommended model.
- **Feature schema:** `feature_schema.json` is a copy of the Phase 3 feature schema.

`care_ml.model_registry.load_model(key)` and `predict_risk(pipeline, threshold, X)` are the entry points for the API.

`backend/results/` (training part) contains:

- `training_summary.json` and `training_summary.csv`;
- `oof_predictions_train.csv`, which holds the OOF probability for every training patient and every model.

## 7. Reproduce

```powershell
cd C:\CARE\backend
python -m care_ml.prepare      # only if backend/data/processed is missing
python -m care_ml.train        # ~6 min (all CPU cores); writes models/ and results/training_*
```

Options:

- `--models logistic_regression decision_tree` trains a subset.
- `--n-jobs 1` runs serially.
- The results are deterministic (seed 42).
