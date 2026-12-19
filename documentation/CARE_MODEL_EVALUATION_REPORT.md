# CARE – Model Evaluation Report (Phase 4)

> **Trained on synthetic data – not for clinical use.**

This report evaluates all five pipelines once on the **untouched test split** (1,250 patients, 247 anemic, 19.8 %). Each model was scored at two cut-offs:

- the default 0.50 threshold;
- its operating threshold, which was fixed on training OOF predictions beforehand.

The test set was not used for tuning, threshold selection or model recommendation.

**Sources:** every number is copied from `backend/results/` (`metrics.json`/`metrics.csv`, `model_comparison.csv`, `false_negative_analysis.json`, `comparison_summary.json`). These files are produced by `python -m care_ml.evaluate`.

## 1. Consolidated comparison (test set)

### 1a. At each model's operating threshold (target OOF recall ≥ 0.90)

| Model | Threshold | Accuracy | Precision | Recall | F1 | F2 | ROC-AUC | TN | FP | FN | TP |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Dummy Classifier (ML baseline) | 0.1978 | 0.198 | 0.198 | 1.000 | 0.330 | 0.552 | 0.500 | 0 | 1003 | 0 | 247 |
| **Logistic Regression** | 0.5296 | 0.799 | 0.495 | 0.887 | **0.636** | **0.766** | **0.919** | 780 | 223 | 28 | 219 |
| Decision Tree | 0.5094 | 0.770 | 0.459 | **0.919** | 0.612 | 0.765 | 0.909 | 735 | 268 | **20** | 227 |
| Random Forest | 0.1647 | 0.782 | 0.472 | 0.887 | 0.616 | 0.754 | 0.907 | 758 | 245 | 28 | 219 |
| Bagging Classifier | 0.1778 | 0.786 | 0.477 | 0.891 | 0.621 | 0.759 | 0.906 | 762 | 241 | 27 | 220 |
| *Clinical rule Hb T3 < 11.0 g/dL (reference, not a model)* | – | 0.854 | 0.596 | 0.802 | 0.684 | 0.750 | 0.834† | 869 | 134 | 49 | 198 |

### 1b. At the default 0.50 threshold

| Model | Accuracy | Precision | Recall | F1 | F2 | ROC-AUC | TN | FP | FN | TP |
|---|---|---|---|---|---|---|---|---|---|---|
| Dummy Classifier | 0.802 | 0.000 | 0.000 | 0.000 | 0.000 | 0.500 | 1003 | 0 | 247 | 0 |
| Logistic Regression | 0.778 | 0.468 | 0.915 | 0.619 | **0.768** | **0.919** | 746 | 257 | 21 | 226 |
| Decision Tree | 0.770 | 0.459 | **0.919** | 0.612 | 0.765 | 0.909 | 735 | 268 | **20** | 227 |
| Random Forest | **0.870** | **0.711** | 0.579 | **0.638** | 0.601 | 0.907 | 945 | 58 | 104 | 143 |
| Bagging Classifier | 0.855 | 0.667 | 0.534 | 0.593 | 0.556 | 0.906 | 937 | 66 | 115 | 132 |

**Notes on the tables:**

- † The rule is a yes/no decision, so its "ROC-AUC" is the balanced accuracy of a single operating point. It is not comparable to a model's ranking AUC.
- ROC-AUC does not depend on the threshold, so it is identical in both tables.
- The Decision Tree gives the same result at 0.50 and 0.5094 because no leaf probability falls between those two values.
- **Accuracy is misleading here.** Dummy reaches 0.802 at 0.50 while catching **no** anemic patient. Random Forest's highest accuracy (0.870) comes with 104 missed cases.

## 2. Best per metric (test set, non-Dummy models)

Dummy reaches recall 1.000 at its operating threshold only because it flags everyone. That is not useful, so it is excluded from these "best" picks. The raw JSON (`comparison_summary.json`) still lists Dummy for recall and fewest FN.

| Metric | Best | Value |
|---|---|---|
| ROC-AUC | Logistic Regression | 0.919 |
| Recall (operating) | Decision Tree | 0.919 |
| F1 (operating) | Logistic Regression | 0.636 |
| F2 (operating) | Logistic Regression | 0.766 |
| Fewest false negatives (operating) | Decision Tree | 20 |
| F1 at 0.50 | Random Forest | 0.638 |
| F2 at 0.50 | Logistic Regression | 0.768 |

## 3. Best overall model: **Logistic Regression**

**Justification:**

- **It was chosen before the test set was used.** It has the highest training CV ROC-AUC, 0.9141 ± 0.0115, more than 1 SE above the rest. See the training report, §5.
- **The test set agrees.** On test it has:
  - the highest ROC-AUC (0.919);
  - the highest F2 (0.766), the metric that weights recall over precision as this screening task needs;
  - the highest F1 among the models at their operating thresholds (0.636).
- **It beats the clinical rule.** Compared with Hb T3 < 11.0, at the operating threshold it catches 21 more anemic patients: 219 against 198 true positives, so FN falls from 49 to 28. The cost is 89 more false alarms (223 against 134).
- **It is the simplest and most explainable model.** Its sparse L1 coefficients suit the planned FastAPI explanation output.

**Trade-off: Decision Tree.** The Decision Tree misses fewer patients on test (20 against 28) at a lower precision (0.459 against 0.495). With the bootstrap and test-set noise involved, a difference of 8 patients out of 247 is small. It would not be appropriate to change the recommendation on test data, because that would turn the test set into a selection set.

**Recall versus the 0.90 target.** LR's operating recall on test is 0.887, slightly below the 0.90 it reached on training OOF predictions. Recall is estimated on only 247 positives, so its standard error is about 0.02, and this gap is within sampling noise. Hitting 0.90 exactly on test is not guaranteed by a threshold fixed on training data. The threshold was not changed after seeing the test result.

## 4. False-negative analysis (operating threshold, test set)

| Model | FN | Miss rate | Median postpartum Hb of FN | FN with Hb 9.5–9.9 | FN with Hb < 9.0 | Median Hb T3 of FN | FN with Hb T3 ≥ 11 | FN by delivery type | Miss rate by delivery type |
|---|---|---|---|---|---|---|---|---|---|
| Dummy | 0 | 0.000 | – | 0 | 0 | – | 0 | – | – |
| Logistic Regression | 28 | 0.113 | 9.8 | 25 | 0 | 11.3 | 28 | cesarean 16, vaginal 10, assisted 2 | ces. 0.16, vag. 0.08, assisted 0.10 |
| Decision Tree | 20 | 0.081 | 9.8 | 18 | 0 | 11.4 | 20 | cesarean 11, vaginal 8, assisted 1 | ces. 0.11, vag. 0.07, assisted 0.05 |
| Random Forest | 28 | 0.113 | 9.8 | 25 | 0 | 11.3 | 28 | cesarean 16, vaginal 10, assisted 2 | ces. 0.16, vag. 0.08, assisted 0.10 |
| Bagging | 27 | 0.109 | 9.8 | 25 | 0 | 11.3 | 27 | cesarean 16, vaginal 9, assisted 2 | ces. 0.16, vag. 0.07, assisted 0.10 |
| Clinical rule Hb T3 < 11 | 49 | 0.198 | 9.7 | 40 | 0 | 11.2 | 49 | cesarean 28, vaginal 19, assisted 2 | ces. 0.27, vag. 0.15, assisted 0.10 |

**Overlap among the four ML models:** 34 anemic test patients are missed by at least one model, and 17 are missed by all four. The 17 shared misses have a median postpartum Hb of 9.8 g/dL. By delivery type they are 10 cesarean, 6 vaginal and 1 assisted.

**Findings:**

1. **The misses are borderline cases.** No model misses a patient with postpartum Hb < 9.0 g/dL. Almost all FNs (25 of 28 for LR) have Hb of 9.5–9.9, just under the 10.0 cut-off.
2. **They look normal before delivery.** Every FN has third-trimester Hb ≥ 11 g/dL (median 11.3). Antenatal data give little warning for them.
3. **Cesarean deliveries are over-represented.** They have the highest miss rate in every model (16 % for LR). Delivery-related blood loss is excluded by Scenario B, because it happens after the prediction time. This is a structural limit of predicting before delivery, not a tuning problem.
4. **Every ML model misses fewer patients than the rule.** The ML models miss 20–28 patients, against 49 for the reference rule.

The per-patient FN list is in `backend/results/false_negatives.csv`.

## 5. Dashboard data (independent of any visualisation)

All dashboard inputs are stored as plain CSV/JSON, and every file carries the disclaimer.

| Chart | File |
|---|---|
| **Approved pie chart:** class distribution (all, train and test; anemic vs not anemic) | `results/class_distribution.json` |
| Metric comparison bars, all 5 models + rule, both thresholds | `results/model_comparison.csv`, `results/metrics.csv`, `results/metrics.json` |
| Confusion matrices | `results/confusion_matrices.json` |
| ROC curves (FPR/TPR per model) | `results/roc_curves.json` |
| False-negative comparison | `results/false_negative_analysis.json`, `results/false_negatives.csv` |
| Best model, best per metric | `results/comparison_summary.json` |
| Per-patient test predictions | `results/test_predictions.csv` |

No chart images were rendered, because matplotlib is not installed and installing it needs your approval. The front end can draw the charts directly from these files.

## 6. Limitations

- **The data are synthetic.** These results say nothing about real clinical performance.
- **Delivery blood loss is out of scope.** It is unavailable at the prediction time, and this limits recall for borderline and cesarean cases.
- **The single test split is small.** With 247 positives, the test metrics carry about ±0.02–0.04 sampling uncertainty.

## 7. Reproduce

```powershell
cd C:\CARE\backend
python -m care_ml.train
python -m care_ml.evaluate
python -m unittest discover -s tests -t . -v
```
