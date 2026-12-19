# CARE — Feature Validation Report (Phase 3)

**Date:** 2026-12-05 · **Scenario:** B (after Consultation 6, before delivery)
**Test suite:** `backend/tests/` — **51 tests, 51 passed, 0 failed** (`python -m unittest discover -s tests -t . -v`, 20 s of test time)
**Full schema:** `FEATURE_SCHEMA.md` · **Decisions:** `PREPROCESSING_REPORT.md` §4

> Trained on synthetic data – not for clinical use.

---

## 1. What the tests prove

| Requirement | Tests | Evidence |
|---|---|---|
| **Exactly 77 model features** | `test_schema.test_exactly_77_model_features`, `test_features.test_exactly_77_features_in_schema_order`, `test_leakage.test_saved_files_contain_only_id_features_and_target`, `test_split.test_source_dataset_unchanged_by_pipeline` | 71 raw + 6 engineered; feature frame 5,000 × 77 in schema order; saved CSVs = `patient_id` + 77 + target |
| Approved structure (§12) | `test_raw_feature_group_sizes_match_section_12_2`, `test_engineered_feature_names_match_approved_list`, `test_exclusion_group_sizes`, `test_every_dataset_column_classified_exactly_once` | Groups 3/12/25/12/19; the 6 approved names exactly; 91 excluded columns with reasons; every one of the 162 columns classified exactly once |
| **No prohibited columns** | `test_feature_frame_has_no_excluded_columns`, `test_leakage_check_rejects_prohibited_column`, `test_named_leakage_columns_are_excluded`, `test_required_inputs_contain_no_leakage_columns` | None of the 91 excluded columns can enter `X`; the guard rejects `postpartum_hemoglobin`, `delivery_type`, `Bishop_score` and `patient_id` when they are injected |
| **No target leakage** | `test_features_do_not_change_when_post_cutoff_data_changes`, `test_postpartum_hb_never_reaches_features`, `test_no_feature_reproduces_the_target`, `test_works_from_required_inputs_only` | Shuffling all 89 excluded columns (everything except the two weights used for weight gain), or adding 5 g/dL to postpartum Hb, leaves the 77 features **bit-identical**. No feature has \|r\| ≥ 0.9 with the target (highest: Hb T3, \|r\| ≈ 0.55). The features can be built from the 73 pre-delivery input columns alone |
| **Correct engineered features** | `test_hemoglobin_and_weight_features`, `test_hypertensive_flags_boundaries`, `test_fgr_flag_boundary`, `test_missing_inputs_give_missing_outputs`, `test_matches_dataset_on_all_5000_patients` | Hand-calculated cases, including boundaries (SBP = 140, DBP = 90, proteinuria = 300 vs 299.9, SBP 139.9, percentile 9 vs 10). On all 5,000 patients the three recalculated diagnoses are **identical** to the dataset's columns (144 / 359 / 275) |
| **Correct target** | `test_target_counts_and_agreement`, `test_threshold_is_strict_less_than_10`, `test_boundary_patients_at_exactly_10_are_negative`, `test_missing_postpartum_hb_raises` | 989 / 4,011; 100% agreement with `postpartum_anemia`; 9.99 → 1, 10.0 → 0; the 149 patients at exactly 10.0 are negative; a missing postpartum Hb raises an error |
| **Correct train/test separation** | `test_sizes_are_75_25`, `test_train_and_test_are_disjoint_and_complete`, `test_class_proportions_preserved`, `test_saved_targets_match_target_rule`, `test_split_is_reproducible`, `test_different_seed_gives_different_split`, `test_saved_features_match_rebuilt_features_row_by_row` | 3,750 / 1,250; no shared `patient_id`; together they cover all 5,000; 742 / 247 positives (19.79% / 19.76%); same seed gives the same split |
| **No unexpected missing values after preprocessing** | `test_no_missing_values_after_preprocessing`, `test_fully_missing_record_is_imputed`, `test_unseen_category_is_ignored_not_an_error`, `test_only_expected_missing_values`, `test_inference_pipeline_from_raw_records` | Train and test output 0 NaN, all finite (89 columns); a record with all 77 features missing is imputed; an unseen category does not crash; before imputation only AUDIT (335) and cytology (257) are missing |
| Preprocessing fitted inside CV folds / on train only | `test_statistics_come_from_training_data_only`, `test_preprocessor_refit_inside_each_cv_fold`, `test_binary_features_are_not_scaled`, `test_scaling_only_for_logistic_regression` | Imputer medians and scaler means equal the training-split (or fold-train) statistics and differ from the full-data statistics; binary columns stay 0/1; only LR scales |
| Data loading & original file preserved | `test_dimensions_and_column_names`, `test_validation_passes_on_approved_dataset`, `test_data_types`, `test_validation_detects_problems`, `test_loader_does_not_modify_source_file`, `test_source_dataset_unchanged_by_pipeline` | 5,000 × 162, names in order; validation catches a missing column, an extra column, an unknown category, an unexpected missing value, a target mismatch and a duplicate ID; SHA-256 unchanged |

### 1.1 Do the tests actually catch bugs? (mutation check)

The code was deliberately broken in memory (source files unchanged) and the relevant tests re-run:

| Injected bug | Tests failing |
|---|---|
| Target threshold 10.0 → 10.05 | 3 of 4 target tests |
| Systolic BP cut-off 140 → 141 | 1 of 5 engineered-feature tests (boundary + full-dataset match) |
| `delivery_type` added to the feature frame | 2 of 2 (column-count and prohibited-column tests) |

---

## 2. Per-feature validation (stored, unimputed train / test files)

Missing = number of missing values in train / test. For binary features the range column shows % = 1; for categorical features it shows level counts.

| # | Feature | Kind | Source | Missing (train / test) | Train | Test |
|---|---|---|---|---|---|---|
| 1 | `hemoglobin_first_trimester` | numeric | raw | 0 / 0 | 9.3 – 15 (median 12.3) | 9.5 – 15.4 (median 12.3) |
| 2 | `hemoglobin_second_trimester` | numeric | raw | 0 / 0 | 8.5 – 14.6 (median 11.5) | 8.6 – 14.8 (median 11.5) |
| 3 | `hemoglobin_third_trimester` | numeric | raw | 0 / 0 | 8.4 – 14.8 (median 11.5) | 8.8 – 14.8 (median 11.5) |
| 4 | `preconception_consultation_recorded` | binary | raw | 0 / 0 | 27.23% = 1 | 28.40% = 1 |
| 5 | `previous_hepatitis_B_vaccination` | binary | raw | 0 / 0 | 86.80% = 1 | 86.24% = 1 |
| 6 | `previous_child_with_NTD` | binary | raw | 0 / 0 | 0.27% = 1 | 0.32% = 1 |
| 7 | `family_history_of_NTD` | binary | raw | 0 / 0 | 0.77% = 1 | 0.48% = 1 |
| 8 | `pregestational_diabetes` | binary | raw | 0 / 0 | 2.21% = 1 | 1.36% = 1 |
| 9 | `epilepsy_on_anticonvulsants` | binary | raw | 0 / 0 | 0.61% = 1 | 0.96% = 1 |
| 10 | `folate_metabolism_disorder` | binary | raw | 0 / 0 | 0.05% = 1 | 0.08% = 1 |
| 11 | `celiac_disease` | binary | raw | 0 / 0 | 1.12% = 1 | 0.80% = 1 |
| 12 | `inflammatory_bowel_disease` | binary | raw | 0 / 0 | 0.80% = 1 | 0.80% = 1 |
| 13 | `methotrexate_use` | binary | raw | 0 / 0 | 0.13% = 1 | 0.16% = 1 |
| 14 | `trimethoprim_use` | binary | raw | 0 / 0 | 0.27% = 1 | 0.32% = 1 |
| 15 | `high_risk_folic_acid_indication` | binary | raw | 0 / 0 | 22.24% = 1 | 20.72% = 1 |
| 16 | `maternal_age` | numeric | raw | 0 / 0 | 16 – 45 (median 29) | 16 – 45 (median 29) |
| 17 | `bmi` | numeric | raw | 0 / 0 | 16.74 – 40.22 (median 24.2) | 16.77 – 40.07 (median 24.145) |
| 18 | `blood_group` | categorical | raw | 0 / 0 | O:1629, A:1590, B:382, AB:149 | O:551, A:534, B:121, AB:44 |
| 19 | `RhD` | binary | raw | 0 / 0 | 84.69% = 1 | 84.64% = 1 |
| 20 | `tobacco_use` | binary | raw | 0 / 0 | 11.97% = 1 | 10.40% = 1 |
| 21 | `alcohol_use` | binary | raw | 0 / 0 | 7.49% = 1 | 7.28% = 1 |
| 22 | `other_psychoactive_substance_use` | binary | raw | 0 / 0 | 3.12% = 1 | 2.80% = 1 |
| 23 | `intimate_partner_violence` | binary | raw | 0 / 0 | 3.87% = 1 | 3.44% = 1 |
| 24 | `folic_acid_started` | binary | raw | 0 / 0 | 92.05% = 1 | 91.44% = 1 |
| 25 | `folic_acid_stopped` | binary | raw | 0 / 0 | 5.73% = 1 | 6.80% = 1 |
| 26 | `potassium_iodide_started` | binary | raw | 0 / 0 | 91.73% = 1 | 92.80% = 1 |
| 27 | `fasting_glucose` | numeric | raw | 0 / 0 | 68 – 110 (median 80) | 68 – 110 (median 80) |
| 28 | `HBsAg_first_trimester` | binary | raw | 0 / 0 | 0.91% = 1 | 0.96% = 1 |
| 29 | `HIV1_HIV2_antibodies_first_trimester` | binary | raw | 0 / 0 | 0.35% = 1 | 0.32% = 1 |
| 30 | `rubella_first_trimester` | binary | raw | 0 / 0 | 91.44% = 1 | 93.52% = 1 |
| 31 | `toxoplasmosis_first_trimester` | binary | raw | 0 / 0 | 30.37% = 1 | 30.96% = 1 |
| 32 | `indirect_coombs_first_trimester` | binary | raw | 0 / 0 | 1.04% = 1 | 0.64% = 1 |
| 33 | `cervical_cytology_status` | categorical | raw | 205 / 52 | normal:2777, not_performed:317, abnormal:283, pending:168 | normal:927, not_performed:106, abnormal:93, pending:72 |
| 34 | `blood_pressure_week6_systolic` | numeric | raw | 0 / 0 | 88 – 149.1 (median 115.3) | 88.4 – 143.3 (median 115) |
| 35 | `blood_pressure_week6_diastolic` | numeric | raw | 0 / 0 | 52 – 92.2 (median 70.7) | 52 – 90.2 (median 70.9) |
| 36 | `PAPP_A` | numeric | raw | 0 / 0 | 0.25 – 3.5 (median 0.96) | 0.26 – 3.11 (median 0.95) |
| 37 | `beta_hCG` | numeric | raw | 0 / 0 | 0.26 – 5 (median 0.99) | 0.27 – 4.13 (median 1.01) |
| 38 | `nuchal_translucency_value` | numeric | raw | 0 / 0 | 0.8 – 3.41 (median 1.83) | 0.8 – 3.13 (median 1.84) |
| 39 | `combined_screening_risk` | categorical | raw | 0 / 0 | low:3682, high:68 | low:1234, high:16 |
| 40 | `gestational_age_at_first_trimester_ultrasound_days` | numeric | raw | 0 / 0 | 77 – 95 (median 84) | 77 – 95 (median 83) |
| 41 | `blood_pressure_week16_systolic` | numeric | raw | 0 / 0 | 90 – 145 (median 117.5) | 90 – 145 (median 117) |
| 42 | `blood_pressure_week16_diastolic` | numeric | raw | 0 / 0 | 55 – 95 (median 72) | 55 – 95 (median 72.4) |
| 43 | `potassium_iodide_supplementation_visit2` | binary | raw | 0 / 0 | 84.93% = 1 | 85.28% = 1 |
| 44 | `potassium_iodide_supplementation_visit3` | binary | raw | 0 / 0 | 78.13% = 1 | 77.44% = 1 |
| 45 | `AUDIT_result` | binary | raw | 250 / 85 | 1.60% = 1 | 1.29% = 1 |
| 46 | `Goodwin_score_visit3` | numeric | raw | 0 / 0 | 0 – 10 (median 2) | 0 – 9 (median 2) |
| 47 | `abdominal_circumference_second_trimester` | numeric | raw | 0 / 0 | 135 – 188.9 (median 163.55) | 138.3 – 189.3 (median 163) |
| 48 | `biparietal_diameter_second_trimester` | numeric | raw | 0 / 0 | 44.3 – 60 (median 52.2) | 42.3 – 59.2 (median 52.2) |
| 49 | `femur_length_second_trimester` | numeric | raw | 0 / 0 | 28.4 – 39.3 (median 33.9) | 28.7 – 39.3 (median 34.1) |
| 50 | `head_circumference_second_trimester` | numeric | raw | 0 / 0 | 165 – 210 (median 185.3) | 165 – 208.9 (median 184.7) |
| 51 | `second_trimester_biometry` | numeric | raw | 0 / 0 | 3 – 97 (median 49.9) | 3 – 95.8 (median 49.7) |
| 52 | `second_trimester_anatomy_scan` | categorical | raw | 0 / 0 | normal:3621, abnormal:129 | normal:1218, abnormal:32 |
| 53 | `blood_pressure_week29_systolic` | numeric | raw | 0 / 0 | 95 – 180 (median 120.1) | 95.6 – 180 (median 119.5) |
| 54 | `blood_pressure_week29_diastolic` | numeric | raw | 0 / 0 | 56 – 115 (median 74.7) | 56 – 112.3 (median 74.9) |
| 55 | `repeated_third_trimester_blood_pressure_systolic` | numeric | raw | 0 / 0 | 95 – 180 (median 120.1) | 95 – 180 (median 119.65) |
| 56 | `repeated_third_trimester_blood_pressure_diastolic` | numeric | raw | 0 / 0 | 56 – 115 (median 75) | 56 – 115 (median 75.1) |
| 57 | `third_trimester_24h_proteinuria_mg` | numeric | raw | 0 / 0 | 20 – 939.6 (median 82.4) | 20 – 799.3 (median 82.35) |
| 58 | `referred_to_gestational_diabetes_clinic` | binary | raw | 0 / 0 | 5.71% = 1 | 5.28% = 1 |
| 59 | `indirect_coombs_second_trimester` | binary | raw | 0 / 0 | 1.36% = 1 | 1.44% = 1 |
| 60 | `GBS_result` | binary | raw | 0 / 0 | 22.99% = 1 | 21.36% = 1 |
| 61 | `Goodwin_score_visit4` | numeric | raw | 0 / 0 | 0 – 10 (median 2) | 0 – 9 (median 2) |
| 62 | `Goodwin_score_visit5` | numeric | raw | 0 / 0 | 0 – 10 (median 2) | 0 – 10 (median 2) |
| 63 | `Goodwin_score_visit6` | numeric | raw | 0 / 0 | 0 – 10 (median 2) | 0 – 10 (median 2) |
| 64 | `potassium_iodide_supplementation_visit4` | binary | raw | 0 / 0 | 71.95% = 1 | 71.28% = 1 |
| 65 | `potassium_iodide_supplementation_visit5` | binary | raw | 0 / 0 | 66.32% = 1 | 65.84% = 1 |
| 66 | `potassium_iodide_supplementation_visit6` | binary | raw | 0 / 0 | 61.63% = 1 | 60.72% = 1 |
| 67 | `estimated_fetal_weight_third_trimester` | numeric | raw | 0 / 0 | 1100 – 2900 (median 1924.2) | 1100 – 2900 (median 1926) |
| 68 | `estimated_fetal_weight_third_trimester_percentile` | numeric | raw | 0 / 0 | 2 – 99 (median 52) | 2 – 99 (median 48) |
| 69 | `abdominal_circumference_third_trimester` | numeric | raw | 0 / 0 | 237.5 – 337.8 (median 288) | 233.7 – 334.3 (median 288.25) |
| 70 | `head_circumference_third_trimester` | numeric | raw | 0 / 0 | 264.5 – 341.8 (median 302.4) | 262 – 345.9 (median 302.3) |
| 71 | `femur_length_third_trimester` | numeric | raw | 0 / 0 | 54 – 69.4 (median 61.1) | 54 – 69.7 (median 61.2) |
| 72 | `hb_trend_t2_minus_t0` | numeric | eng | 0 / 0 | -1.7 – 0.6 (median -0.7) | -1.7 – 0.7 (median -0.7) |
| 73 | `hb_min_antenatal` | numeric | eng | 0 / 0 | 8.4 – 14.6 (median 11.4) | 8.6 – 14.7 (median 11.4) |
| 74 | `weight_gain_to_visit6` | numeric | eng | 0 / 0 | 3.4 – 14.6 (median 9.6) | 3.6 – 14.5 (median 9.5) |
| 75 | `preeclampsia_pre_delivery` | binary | eng | 0 / 0 | 2.91% = 1 | 2.80% = 1 |
| 76 | `gestational_hypertension_pre_delivery` | binary | eng | 0 / 0 | 7.09% = 1 | 7.44% = 1 |
| 77 | `fetal_growth_restriction_pre_delivery` | binary | eng | 0 / 0 | 5.17% = 1 | 6.48% = 1 |

**Observations**
- Train and test distributions agree closely for every feature (stratified random split). The largest relative gap is in rare binary flags, e.g., fetal growth restriction 5.17% vs 6.48% — expected sampling variation at 1,250 rows.
- Only two features have missing values before imputation, both missing at random and both expected.
- After preprocessing: 89 columns, 0 missing, all finite (§1).

---

## 3. Preprocessed output columns (89)

`numeric__<36 numeric features>` · `binary__<37 binary features>` · one-hot:
`blood_group_{A, AB, B, O, missing}`, `cervical_cytology_status_{abnormal, normal, not_performed, pending, missing}`, `combined_screening_risk_{high, low, missing}`, `second_trimester_anatomy_scan_{abnormal, normal, missing}`.
The full ordered list is in `backend/data/processed/feature_schema.json` → `preprocessed_output_columns`.

---

## 4. Residual risks

| Risk | Status |
|---|---|
| A new data file with different category labels | Validation fails loudly (unknown category). At inference, unseen labels are encoded as all-zero instead of crashing |
| Someone adds a column to `RAW_FEATURES` | `check_schema_integrity` and the count/group tests fail unless the approved architecture is changed deliberately |
| Fitting a preprocessor outside a pipeline in Phase 4 | Prevented by convention only. Phase 4 code must use `Pipeline([preprocess, classifier])` inside `GridSearchCV` / `cross_val_predict` — add a test for that in Phase 4 |
| Synthetic-data validity | Out of scope for these tests; see `CARE_DATASET_ANALYSIS.md` §9 |
