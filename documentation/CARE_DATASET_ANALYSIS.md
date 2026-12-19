# CARE — Dataset Analysis (Phase 2)

**Project:** CARE (Clinical Anemia Risk Evaluation) — postpartum anemia risk prediction
**Files analysed (read-only):** `dataset/Complete Pregnant patients - Synthetic Dataset.xlsx` (all 9 sheets), `dataset/Dictionary.csv`
**Date:** 2026-12-05
**Scope:** Analysis only. The original files were not modified. No preprocessing pipeline was built, no model was trained and no prediction was made. All figures below were computed directly from the data; the only statistics used are descriptive (counts, means, correlations, chi-square/Cramér's V, single-variable AUCs).

> Trained on synthetic data – not for clinical use.

> **Method note.** `openpyxl` is not installed, and Phase 1 said not to install packages, so the workbook was read with a small Python-standard-library XLSX reader (`zipfile` + XML parsing) that only reads the file. Every sheet, cell and value was loaded; the cell counts were checked against the README sheet (5,000 × 162).

---

## 1. Dataset Overview

### 1.1 Workbook contents

| Sheet | Shape | Content |
|---|---|---|
| `README` | 8 × 2 | Describes the artefacts; says 5,000 synthetic pregnancies, 162 variables |
| `dataset_en` | **5,000 × 162** | The data: one row = one synthetic pregnant woman |
| `data_dictionary_en` | 162 × 9 | Variable name, type, description, collection time ("Harvest time"), normal value, reference link, allowed values, source variable, derivation rule |
| `validation_summary` | 15 × 2 | Prevalences of the main outcomes, and the count of rule violations (regenerated until 0) |
| `validation_standards` | 13 × 3 | Exposed-vs-reference comparisons (e.g., gestational diabetes by BMI ≥ 30) |
| `missingness` | 162 × 2 | Missing % per variable (**old variable names, incomplete — see §6.4**) |
| `generation_rules` | 11 × 2 | How derived variables were generated |
| `clinical_assumptions` | 7 × 2 | Modelling assumptions |
| `limitations` | 6 × 2 | Stated limitations |

`Dictionary.csv` (semicolon-separated, UTF-8 with BOM, 162 rows × 9 columns) is **identical** to the `data_dictionary_en` sheet: same 162 variable names, and no differences in Type, Harvest time, Allowed_values or Derivation_rule. Every one of the 162 dataset columns has exactly one dictionary entry, and every dictionary entry is a column in the dataset.

### 1.2 Core facts

| Item | Value |
|---|---|
| Records | 5,000 |
| Columns | 162 (1 ID + 161 variables) |
| Dictionary types | 69 Binary · 59 Continuous · 17 Categorical · 16 Date · 1 Ordinal |
| Stored types (as parsed) | 76 integer · 53 float · 16 date (ISO strings) · 17 text (incl. ID) |
| Unique `patient_id` | 5,000 (format `P00001`–`P05000`, no gaps, no duplicates) |
| Fully duplicated rows | 0 (also 0 after ignoring `patient_id`) |
| Repeated patients / multiple pregnancies per patient | None — one row per patient; patient-level data leakage between train and test is not possible |
| Missing cells | 17,376 of 810,000 (2.15%) in 13 columns |
| Rows with ≥ 1 missing value | 4,989 (99.8%) → dropping incomplete rows is not an option |
| Constant columns | 8 (§2.3) |
| Duplicate columns | 2 pairs (§2.3) |
| Calendar span | Last menstrual period (LMP) 2023-01-01 → 2024-12-31; deliveries 2023-09-02 → 2025-10-16 |

### 1.3 Time structure (checked against the dates)

Gestational age (GA) at each visit, computed as visit date − LMP:

| Visit | Dictionary label | Observed GA | Hb drawn here |
|---|---|---|---|
| Preconception | when applicable (27.5% of women) | 30–365 days before LMP | — |
| Consultation 1 | ≤ 12 weeks | 7.0–12.0 wk | **Hb T1** (first trimester) |
| 1T ultrasound | 11–13 weeks | 11.0–12.9 wk | — |
| Consultation 2 | ~16 weeks | 15–17 wk | — |
| Consultation 3 | ~20–22 weeks | 20–22 wk | **Hb T2** (second trimester) |
| Consultation 4 | ~28–30 weeks | 28–30 wk | — |
| Consultation 5 | ~32 weeks | 31.7–32.7 wk | — |
| Consultation 6 | ~34–36 weeks | 34–36 wk | **Hb T3** (third trimester) |
| Consultation 7 | term / admission | 34.1–39.0 wk; **same day as delivery in 772 women (15.4%)** | — |
| Delivery | — | 34.1–41.5 wk (5.0% preterm) | — |
| Consultation 8 | 4–6 weeks postpartum | delivery + 28–42 days | **Postpartum Hb (target)** |
| 4-month follow-up | — | delivery + 106–135 days | — |
| 6-month follow-up | — | delivery + 166–195 days | — |

All 10 consecutive visit-date pairs are in order (0 violations). Consultation 6 is always on or before delivery (0–52 days, median 29).

**Proposed mapping to CARE's T0–T3 notation (please confirm):** T0 = first trimester (Consultation 1), T1 = second trimester (Consultation 3), T2 = third trimester (Consultation 6), T3 = postpartum (Consultation 8). This matches the four hemoglobin measurements in the data.

---

## 2. Data Quality

### 2.1 Distributions — key numerical variables

| Variable | Mean | SD | Min | Median | Max |
|---|---|---|---|---|---|
| hemoglobin_first_trimester (g/dL) | 12.29 | 0.91 | 9.3 | 12.3 | 15.4 |
| hemoglobin_second_trimester | 11.51 | 0.91 | 8.5 | 11.5 | 14.8 |
| hemoglobin_third_trimester | 11.60 | 0.90 | 8.4 | 11.5 | 14.8 |
| **postpartum_hemoglobin** | **10.86** | **1.04** | **7.0** | **10.8** | **14.0** |
| maternal_age (years) | 29.0 | 6.6 | 16 | 29 | 45 |
| bmi (kg/m²) | 25.4 | 5.5 | 16.7 | 24.2 | 40.2 |
| height_m | 1.63 | 0.07 | 1.45 | 1.63 | 1.85 |
| visit1_weight_kg | 67.5 | 15.9 | 35.4 | 64.5 | 124.4 |
| total_weight_gain (kg) | 11.4 | 3.1 | 5.0 | 12.0 | 17.9 |
| fasting_glucose (mg/dL) | 79.7 | 7.4 | 68 | 80 | 110 |
| BP week 29 systolic/diastolic | 121.9 / 76.1 | 12.9 / 9.2 | 95 / 56 | 120 / 74.7 | 180 / 115 |
| third_trimester_24h_proteinuria_mg | 95.4 | 82.7 | 20 | 82.4 | 939.6 |
| estimated_fetal_weight_third_trimester (g) | 1,930 | 240 | 1,100 | 1,925 | 2,900 |
| Bishop_score | 5.67 | 2.67 | 1 | 6 | 10 |
| gestational_age_at_delivery_weeks | 39.07 | 1.22 | 34.09 | 39.17 | 41.5 |
| birth_weight_g | 3,396 | 475 | 1,500 | 3,414 | 5,015 |
| EPDS_score (depression screen, postpartum) | 4.84 | 3.43 | 0 | 5 | 20 |

All values are within the dictionary's plausible ranges. All hemoglobin values are rounded to 0.1 g/dL. Many variables are clipped at round limits (e.g., blood pressure at week 16 exactly 90–145, head circumference exactly 165–210 mm, total weight gain 5.0–17.9, postpartum weight loss exactly 5.0–8.0 kg), which suggests the generator bounded values or redrew them until they fell in range.

### 2.2 Distributions — categorical and binary variables

| Variable | Distribution |
|---|---|
| delivery_type | vaginal 3,166 (63.3%) · cesarean 1,481 (29.6%) · assisted_vaginal 353 (7.1%) |
| blood_group | O 2,180 · A 2,124 · B 503 · AB 193 |
| RhD positive | 84.7% |
| cervical_cytology_status | normal 3,704 · not_performed 423 · abnormal 376 · pending 240 · missing 257 |
| combined_screening_risk | low 4,916 · high 84 |
| second_trimester_anatomy_scan | normal 4,839 · abnormal 161 |
| fetal_presentation | cephalic 4,776 · breech 152 · other 72 |
| Goodwin risk (visits 3/4/5/6/8), "high" | 48 / 67 / 99 / 131 / 159 |
| breastfeeding postpartum / 4 mo / 6 mo, "exclusive" | 3,444 / 2,102 / 434 |
| contraceptive_method | none 1,345 · IUD 1,142 · barrier 1,032 · implant 595 · pill 541 · other 345 |

Binary prevalences (selected): folic acid started 91.9% · high-risk folic-acid indication 21.9% · tobacco 11.6% · alcohol 7.4% · intimate-partner violence 3.8% · pre-gestational diabetes 2.0% · celiac 1.0% · IBD 0.8% · gestational-diabetes referral 5.6% · gestational hypertension 7.18% · pre-eclampsia 2.88% · fetal growth restriction 5.5% · Group B strep (GBS) positive 22.6% · labour induction 19.0% · preterm 5.0% · macrosomia 9.0% · antenatal anemia T1/T2/T3 7.10% / 11.98% / 9.18%.

The `validation_summary` prevalences (gestational diabetes 5.6, gestational hypertension 7.18, pre-eclampsia 2.88, prematurity 5, cesarean 29.62, growth restriction 5.5, macrosomia 9, anemia 7.1/11.98/9.18/19.78) were **all reproduced exactly** from the data.

### 2.3 Structural redundancies found

| Finding | Columns | Consequence |
|---|---|---|
| **Constant (one value only)** | `dating_confirmed_by_first_trimester_ultrasound` (all 1), `fetal_heartbeat_present_visit2…7` (6 columns, all 1), `rubella_second_trimester` (all 0 when present) | No information — drop |
| **Identical columns** | `HIV1_HIV2_antibodies_third_trimester` ≡ `HIV1_HIV2_antibodies_first_trimester`; `intrapartum_antibiotic_prophylaxis` ≡ `GBS_result` | Drop one of each pair |
| **Calculated directly from other columns (all rules checked: 0 violations)** | anemia flags T1/T2/T3 (from Hb < 11 / 10.5 / 10.5), BMI, folic-acid dose, Goodwin risk categories, gestational-diabetes referral, fetal growth restriction, gestational hypertension, pre-eclampsia, total weight gain, postpartum weight loss, preterm, macrosomia, EPDS ≥ 12, contraception in use, estimated due date = LMP + 280 | Keep either the source value or the derived one, not both |
| **Near-duplicates (r ≥ 0.95)** | All 10 weight measurements (r = 0.987–0.9997); BP week 29 vs repeated 3T BP (r ≈ 0.95); Hb T2 vs Hb T3 (r = 0.954) | Collinearity — matters for Logistic Regression coefficients and for interpreting feature importance |
| `folic_acid_dose` vs `high_risk_folic_acid_indication` | r = 1.0 among women who started folic acid | Redundant |

### 2.4 Mismatches between dictionary and data (labels only — no wrong data found)

| Variable | Dictionary allowed values | Actual values |
|---|---|---|
| cervical_cytology_status | normal; altered; pending; not done | normal; **abnormal**; pending; **not_performed** |
| second_trimester_anatomy_scan, pelvic_floor_status | normal; altered | normal; **abnormal** |
| fetal_presentation | cephalic; pelvic; other | cephalic; **breech**; other |
| breastfeeding_* (3 columns) | exclusive; mixed; artificial | exclusive; mixed; **formula** |
| delivery_type | vaginal; cesarean section; instrumental vaginal delivery | vaginal; **cesarean**; **assisted_vaginal** |
| HIV1_HIV2_antibodies_third_trimester | 0; 1; empty/NA | never empty (copy of T1) |
| Bishop_score | integer 0–13 | 1–10 |
| blood_pressure_week6_* | description says "pre-conception consultation" | collected at Consultation 1 (week 6 ≈ 7–12 wk in the data) |
| delivery_date | description says "Due date" | it is the actual delivery date |
| maternal_age | "age at the time of delivery", collected at "Initial consultation" | ambiguous; integer 16–45 |
| gestational_age_at_first_trimester_ultrasound_days | derivation: ultrasound date − LMP | differs for 4,347 rows by −10 to +10 days — deliberate ("synthetic ultrasound discrepancy") |
| indirect_coombs_second_trimester | named "second trimester" | collected at Consultation 4 (28–30 wk), which is the 3rd trimester |

The CARE schema should be built from the **actual values**, not the dictionary's allowed values.

---

## 3. Complete Feature Inventory (all 162 columns)

**Category key:** A = patient identification · B = pre-pregnancy · C = first trimester · D = second trimester · E = third trimester (including Consultation 7, term/admission) · F = delivery · G = postpartum (4–6 weeks) · H = 4- and 6-month follow-up.
**Status** = proposed use under the recommended prediction time (§8); "A & B" = usable in both scenarios; "B only" = usable only in Scenario B; "B+ sensitivity analysis only" = Consultation 7 variables, kept out of the primary model (§7.4).

| Category | Count |
|---|---|
| A Patient identification | 1 |
| B Pre-pregnancy | 12 |
| C First trimester | 36 |
| D Second trimester | 24 |
| E Third trimester (42 at Consultations 4–6 + 10 at Consultation 7) | 52 |
| F Delivery | 8 |
| G Postpartum | 21 |
| H 4/6-month follow-up | 8 |
| **Total** | **162** |

*Placement rules.* Categories follow the dictionary's collection time. B holds the preconception visit and medical history that exists before pregnancy (recorded at Consultation 1). Variables collected at Consultation 1 or the 1T ultrasound are C; Consultations 2–3 are D; Consultations 4–7 (≥ 28 weeks) are E. `fetal_growth_restriction` (from the 32-week fetal-weight percentile) and `gestational_hypertension` (from 28–36-week measurements) are E. `preeclampsia` is F, as the dictionary says, although it is calculated entirely from E inputs (§7.3).

| # | Column | Cat | Type | Clinical meaning | Time point | Allowed values (dictionary) | Missing % | Unique | Status |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `patient_id` | A | Categorical | Unique synthetic identifier for pregnant women. | All lines | P00001...P99999 | 0.0 | 5000 | ID – exclude |
| 2 | `preconception_consultation_recorded` | B | Binary | Registered pre-conception consultation | Preconception (when applicable) | 0; 1 | 0.0 | 2 | A & B |
| 3 | `preconception_consultation_date` | B | Date | Date of pre-conception consultation | Preconception (when applicable) | Valid date or empty | 72.48 | 705 | Raw date – drop/convert |
| 4 | `folic_acid_dose` | C | Continuous | Folic acid dose (µg/day) | C 1 (≤12 weeks) | Continuous numerical value (µg/day) | 8.1 | 2 | A & B · from high-risk flag |
| 5 | `folic_acid_started` | C | Binary | Start folic acid (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 6 | `folic_acid_stopped` | C | Binary | Discontinuation of folic acid (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 7 | `HBsAg_first_trimester` | C | Binary | Hepatitis B surface antigen (HBsAg) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 8 | `alcohol_use` | C | Binary | Alcohol consumption (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 9 | `height_m` | C | Continuous | Height (m) | C 1 (≤12 weeks) | Decimal number (m) | 0.0 | 41 | A & B |
| 10 | `anemia_first_trimester` | C | Binary | Hemoglobin-derived anemia in blood count (Yes/No) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B · Hb_1T<11 |
| 11 | `HIV1_HIV2_antibodies_first_trimester` | C | Binary | HIV-1/HIV-2 antibodies (screening) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 12 | `cervical_cytology_status` | C | Categorical | Cytology: normal/abnormal/pending/not performed | C 1 (≤12 weeks) | normal; altered; pending; not done | 5.14 | 4 | A & B |
| 13 | `indirect_coombs_first_trimester` | C | Binary | Irregular agglutinins / Indirect Coombs test (positive/negative) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 14 | `estimated_due_date` | C | Date | Estimated date of delivery | C 1 (≤12 weeks) | Valid date | 0.0 | 730 | Raw date – drop/convert · LMP+280 |
| 15 | `last_menstrual_period` | C | Date | Date of last menstrual period | C 1 (≤12 weeks) | Valid date | 0.0 | 730 | Raw date – drop/convert |
| 16 | `dating_confirmed_by_first_trimester_ultrasound` | C | Binary | Ultrasound dating confirmed (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 17 | `fasting_glucose` | C | Continuous | Fasting blood glucose (mg/dL) | C 1 (≤12 weeks) | Integer >= 0 (mg/dL) | 0.0 | 43 | A & B |
| 18 | `blood_group` | C | Categorical | A, B, AB, O | C 1 (≤12 weeks) | A; B; AB; O | 0.0 | 4 | A & B |
| 19 | `bmi` | C | Continuous | Body mass index (kg/m²) | C 1 (≤12 weeks) | Decimal number (kg/m²) | 0.0 | 1750 | A & B · wt/ht² |
| 20 | `potassium_iodide_started` | C | Binary | Start with potassium iodide (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 21 | `other_psychoactive_substance_use` | C | Binary | Consumption of other SPA (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 22 | `PAPP_A` | C | Continuous | PAPP-A Value | C 1 (≤12 weeks) | Continuous numeric | 0.0 | 230 | A & B |
| 23 | `blood_pressure_week6_diastolic` | C | Continuous | Diastolic blood pressure during preconception consultation | C 1 (≤12 weeks) | Plausible numerical value according to… | 0.0 | 342 | A & B |
| 24 | `blood_pressure_week6_systolic` | C | Continuous | Systolic blood pressure during pre-conception consultation | C 1 (≤12 weeks) | Plausible numerical value according to… | 0.0 | 458 | A & B |
| 25 | `visit1_weight_kg` | C | Continuous | Weight at visit 1 (initial / baseline) (kg) | C 1 (≤12 weeks) | Plausible numerical value according to… | 0.0 | 722 | A & B |
| 26 | `RhD` | C | Binary | RhD (positive/negative) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 27 | `combined_screening_risk` | C | Categorical | Combined tracking (low/high) | C 1 (≤12 weeks) | low; high | 0.0 | 2 | A & B |
| 28 | `rubella_first_trimester` | C | Binary | Rubella IgG (immunity): positive = immune; negative = not immune | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 29 | `nuchal_translucency_value` | C | Continuous | Nuchal translucency (mm) or normal/abnormal | C 1 (≤12 weeks) | Continuous numerical value (mm) | 0.0 | 235 | A & B |
| 30 | `tobacco_use` | C | Binary | Tobacco use (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 31 | `toxoplasmosis_first_trimester` | C | Binary | IgG Toxoplasmosis (immunity): positive = immune; negative = not immune | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 32 | `intimate_partner_violence` | C | Binary | Screening for violence in intimate relationships (yes/no) | C 1 (≤12 weeks) | 0; 1 | 0.0 | 2 | A & B |
| 33 | `beta_hCG` | C | Continuous | beta-hCG value | C 1 (≤12 weeks) | Continuous numeric | 0.0 | 284 | A & B |
| 34 | `fetal_heartbeat_present_visit2` | D | Binary | Audible/present fetal heartbeat (Yes/No) | C 2 (~16 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 35 | `ultrasound_adjusted_estimated_due_date` | D | Date | Estimated date of delivery after determining the definitive gestatio… | C 2 (~16 weeks) | Valid date | 0.0 | 732 | Raw date – drop/convert |
| 36 | `potassium_iodide_supplementation_visit2` | D | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 2 (~16 weeks) | 0; 1 | 0.0 | 2 | B only |
| 37 | `blood_pressure_week16_diastolic` | D | Continuous | Diastolic blood pressure at the 16th week visit. | C 2 (~16 weeks) | Plausible numerical value according to… | 0.0 | 378 | B only |
| 38 | `blood_pressure_week16_systolic` | D | Continuous | Systolic blood pressure at the 16th week visit. | C 2 (~16 weeks) | Plausible numerical value according to… | 0.0 | 524 | B only |
| 39 | `visit2_weight_kg` | D | Continuous | Weight at consultation 2 (kg) | C 2 (~16 weeks) | Plausible numerical value according to… | 0.0 | 712 | B only |
| 40 | `abdominal_circumference_second_trimester` | D | Continuous | Abdominal circumference (mm) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 461 | B only |
| 41 | `AUDIT_result` | D | Binary | Audit result (negative/positive) | C 3 (~20–22 weeks) | 0; 1 | 6.7 | 2 | B only |
| 42 | `anemia_second_trimester` | D | Binary | Hemoglobin-derived anemia in blood count (Yes/No) | C 3 (~20–22 weeks) | 0; 1 | 0.0 | 2 | B only · Hb_2T<10.5 |
| 43 | `fetal_heartbeat_present_visit3` | D | Binary | Audible/present fetal heartbeat (Yes/No) | C 3 (~20–22 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 44 | `biparietal_diameter_second_trimester` | D | Continuous | Biparietal diameter (mm) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 151 | B only |
| 45 | `second_trimester_biometry` | D | Continuous | Fetal measurements (may be broken down) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 714 | B only |
| 46 | `femur_length_second_trimester` | D | Continuous | Femur length (mm) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 105 | B only |
| 47 | `Goodwin_risk_visit3` | D | Categorical | Risk derived from the Goodwin scale | C 3 (~20–22 weeks) | low; medium; high | 0.0 | 3 | B only · from score |
| 48 | `Goodwin_score_visit3` | D | Continuous | Modified Goodwin Scale (integer) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 11 | B only |
| 49 | `head_circumference_second_trimester` | D | Continuous | Head circumference (mm) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 421 | B only |
| 50 | `potassium_iodide_supplementation_visit3` | D | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 3 (~20–22 weeks) | 0; 1 | 0.0 | 2 | B only |
| 51 | `second_trimester_anatomy_scan` | D | Categorical | Fetal morphology: normal/abnormal | C 3 (~20–22 weeks) | normal; altered | 0.0 | 2 | B only |
| 52 | `visit3_weight_kg` | D | Continuous | Weight at consultation 3 (kg) | C 3 (~20–22 weeks) | Plausible numerical value according to… | 0.0 | 706 | B only |
| 53 | `rubella_second_trimester` | D | Binary | Repeat IgG Rubella test if 1T is negative (conditional) | C 3 (~20–22 weeks) | 0; 1; empty/NA when not applicable | 91.96 | 1 | Constant – drop |
| 54 | `toxoplasmosis_second_trimester` | D | Binary | Repeat IgG Toxoplasmosis test if 1T is negative (conditional) | C 3 (~20–22 weeks) | 0; 1; empty/NA when not applicable | 30.52 | 2 | B only |
| 55 | `fetal_heartbeat_present_visit4` | E | Binary | Audible/present fetal heartbeat (Yes/No) | C 4 (~28–30 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 56 | `indirect_coombs_second_trimester` | E | Binary | Indirect Coombs test, 2nd stage (positive/negative) | C 4 (~28–30 weeks) | 0; 1 | 0.0 | 2 | B only |
| 57 | `Goodwin_risk_visit4` | E | Categorical | Risk derived from the Goodwin scale | C 4 (~28–30 weeks) | low; medium; high | 0.0 | 3 | B only · from score |
| 58 | `Goodwin_score_visit4` | E | Continuous | Modified Goodwin Scale (integer) | C 4 (~28–30 weeks) | Plausible numerical value according to… | 0.0 | 11 | B only |
| 59 | `potassium_iodide_supplementation_visit4` | E | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 4 (~28–30 weeks) | 0; 1 | 0.0 | 2 | B only |
| 60 | `blood_pressure_week29_diastolic` | E | Continuous | Diastolic blood pressure at the 29th week visit. | C 4 (~28–30 weeks) | Plausible numerical value according to… | 0.0 | 476 | B only |
| 61 | `blood_pressure_week29_systolic` | E | Continuous | Systolic blood pressure at the 29th week visit. | C 4 (~28–30 weeks) | Plausible numerical value according to… | 0.0 | 635 | B only |
| 62 | `OGTT_fasting_glucose` | E | Continuous | Fasting blood glucose in the 75g OGTT (mg/dL) | C 4 (~28–30 weeks) | Integer >= 0 (mg/dL) or NA | 1.86 | 34 | B only |
| 63 | `OGTT_1h_glucose` | E | Continuous | Blood glucose 1 hour after loading 75g (mg/dL) | C 4 (~28–30 weeks) | Integer >= 0 (mg/dL) or NA | 1.86 | 120 | B only |
| 64 | `OGTT_2h_glucose` | E | Continuous | Blood glucose 2h after loading 75 (mg/dL) | C 4 (~28–30 weeks) | Integer >= 0 (mg/dL) or NA | 1.86 | 105 | B only |
| 65 | `OGTT_performed` | E | Binary | Oral glucose tolerance test performed (yes/no) | C 4 (~28–30 weeks) | 0; 1 | 0.0 | 2 | B only |
| 66 | `visit4_weight_kg` | E | Continuous | Weight at consultation 4 (kg) | C 4 (~28–30 weeks) | Plausible numerical value according to… | 0.0 | 684 | B only |
| 67 | `referred_to_gestational_diabetes_clinic` | E | Binary | Referring to DG consultation (yes/no) | C 4 (~28–30 weeks) | 0; 1 | 0.0 | 2 | B only · from glucose/OGTT |
| 68 | `fetal_heartbeat_present_visit5` | E | Binary | Audible/present fetal heartbeat (Yes/No) | C 5 (~32 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 69 | `femur_length_third_trimester` | E | Continuous | femur length | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 137 | B only |
| 70 | `estimated_fetal_weight_third_trimester` | E | Continuous | Fetal weight estimate | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 3736 | B only |
| 71 | `Goodwin_risk_visit5` | E | Categorical | Risk derived from the Goodwin scale | C 5 (~32 weeks) | low; medium; high | 0.0 | 3 | B only · from score |
| 72 | `Goodwin_score_visit5` | E | Continuous | Modified Goodwin Scale (integer) | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 11 | B only |
| 73 | `potassium_iodide_supplementation_visit5` | E | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 5 (~32 weeks) | 0; 1 | 0.0 | 2 | B only |
| 74 | `abdominal_circumference_third_trimester` | E | Continuous | Abdominal circumference | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 707 | B only |
| 75 | `head_circumference_third_trimester` | E | Continuous | Head circumference | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 574 | B only |
| 76 | `visit5_weight_kg` | E | Continuous | Weight at consultation 5 (kg) | C 5 (~32 weeks) | Plausible numerical value according to… | 0.0 | 674 | B only |
| 77 | `HBsAg_third_trimester` | E | Binary | Repeat HBsAg test if not vaccinated and first test negative (conditi… | C 6 (~34–36 weeks) | 0; 1; empty/NA when not applicable | 86.72 | 2 | B only |
| 78 | `anemia_third_trimester` | E | Binary | Hemoglobin-derived anemia in blood count (Yes/No) | C 6 (~34–36 weeks) | 0; 1 | 0.0 | 2 | B only · Hb_3T<10.5 |
| 79 | `HIV1_HIV2_antibodies_third_trimester` | E | Binary | HIV-1/HIV-2 antibodies (screening) | C 6 (~34–36 weeks) | 0; 1; empty/NA when not applicable | 0.0 | 2 | Duplicate – drop · = HIV 1T (identical) |
| 80 | `fetal_heartbeat_present_visit6` | E | Binary | Audible/present fetal heartbeat (Yes/No) | C 6 (~34–36 weeks) | 0; 1 | 0.0 | 1 | Constant – drop |
| 81 | `GBS_result` | E | Binary | GBS (positive/negative) | C 6 (~34–36 weeks) | 0; 1 | 0.0 | 2 | B only |
| 82 | `Goodwin_risk_visit6` | E | Categorical | Risk derived from the Goodwin scale | C 6 (~34–36 weeks) | low; medium; high | 0.0 | 3 | B only · from score |
| 83 | `Goodwin_score_visit6` | E | Continuous | Modified Goodwin Scale (integer) | C 6 (~34–36 weeks) | Plausible numerical value according to… | 0.0 | 11 | B only |
| 84 | `potassium_iodide_supplementation_visit6` | E | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 6 (~34–36 weeks) | 0; 1 | 0.0 | 2 | B only |
| 85 | `visit6_weight_kg` | E | Continuous | Weight at consultation 6 (kg) | C 6 (~34–36 weeks) | Plausible numerical value according to… | 0.0 | 665 | B only |
| 86 | `toxoplasmosis_third_trimester` | E | Binary | Repeat IgG Toxoplasmosis test if 2T is negative (conditional) | C 6 (~34–36 weeks) | 0; 1; empty/NA when not applicable | 31.1 | 2 | B only |
| 87 | `intrapartum_antibiotic_prophylaxis` | E | Binary | Need for intrapartum antibiotic therapy (yes/no) | C 7 (term 36–40 weeks / delivery) | 0; 1 | 0.0 | 2 | Duplicate – drop · = GBS_result (identical) |
| 88 | `fetal_presentation` | E | Categorical | Cephalic/pelvic/other | C 7 (term 36–40 weeks / delivery) | cephalic; pelvic; other | 0.0 | 3 | B+ sensitivity analysis only (visit 7, may coincide with delivery) |
| 89 | `fetal_heartbeat_present_visit7` | E | Binary | Audible/present fetal heartbeat (Yes/No) | C 7 (term 36–40 weeks / delivery) | 0; 1 | 0.0 | 1 | Constant – drop |
| 90 | `Bishop_score` | E | Continuous | Bishop's Index | C 7 (term 36–40 weeks / delivery) | Integer 0–13 | 0.0 | 10 | B+ sensitivity analysis only (visit 7, may coincide with delivery) – proxy of delivery mode |
| 91 | `referral_hospital_consultation` | E | Binary | Did you have a referral consultation at the place of delivery (yes/no) | C 7 (term 36–40 weeks / delivery) | 0; 1 | 0.0 | 2 | B+ sensitivity analysis only (visit 7, may coincide with delivery) |
| 92 | `instructed_on_fetal_movement_counting` | E | Binary | Instructed on counting fetal movements (yes/no) | C 7 (term 36–40 weeks / delivery) | 0; 1 | 0.0 | 2 | B+ sensitivity analysis only (visit 7, may coincide with delivery) |
| 93 | `potassium_iodide_supplementation_visit7` | E | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 7 (term 36–40 weeks / delivery) | 0; 1 | 0.0 | 2 | B+ sensitivity analysis only (visit 7, may coincide with delivery) |
| 94 | `visit7_weight_kg` | E | Continuous | Weight at consultation 7 (kg) | C 7 (term 36–40 weeks / delivery) | Plausible numerical value according to… | 0.0 | 645 | B+ sensitivity analysis only (visit 7, may coincide with delivery) |
| 95 | `breastfeeding_postpartum` | G | Categorical | Exclusive/mixed/no | C 8 (4–6 wk pp) | exclusive; mixed; artificial | 0.0 | 3 | LEAK – exclude |
| 96 | `uterine_fundal_height_postpartum` | G | Continuous | Uterine involution (uterine fundus height) | C 8 (4–6 wk pp) | Plausible numerical value according to… | 5.24 | 36 | LEAK – exclude |
| 97 | `postpartum_anemia` | G | Binary | Hemoglobin-derived anemia in blood count (Yes/No) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | TARGET – exclude |
| 98 | `scar_healing_normal` | G | Binary | Suture healing/normal scar (yes/no) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 99 | `EPDS_ge_12` | G | Binary | EPDS ≥12 (yes/no) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 100 | `EPDS_score` | G | Continuous | EPDS Score | C 8 (4–6 wk pp) | Integer 0–30 | 0.0 | 20 | LEAK – exclude |
| 101 | `Goodwin_risk_visit8` | G | Categorical | Risk derived from the Goodwin scale | C 8 (4–6 wk pp) | low; medium; high | 0.0 | 3 | LEAK – exclude |
| 102 | `Goodwin_score_visit8` | G | Continuous | Modified Goodwin Scale (integer) | C 8 (4–6 wk pp) | Plausible numerical value according to… | 0.0 | 11 | LEAK – exclude |
| 103 | `potassium_iodide_supplementation_visit8` | G | Binary | Adherence to potassium iodide supplementation (Yes/No) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 104 | `lochia_normal` | G | Binary | Lochia/normal vaginal discharge (yes/no) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 105 | `contraceptive_method` | G | Categorical | Type of method (pill, IUD, barrier, none, etc.) | C 8 (4–6 wk pp) | pill; IUD; barrier; implant; none; other | 0.0 | 6 | LEAK – exclude |
| 106 | `postpartum_blood_pressure_diastolic` | G | Continuous | Diastolic blood pressure in the postpartum period (≤42 days postpart… | C 8 (4–6 wk pp) | Plausible numerical value according to… | 0.0 | 389 | LEAK – exclude |
| 107 | `postpartum_blood_pressure_systolic` | G | Continuous | Systolic blood pressure in the postpartum period (up to 6 weeks post… | C 8 (4–6 wk pp) | Plausible numerical value according to… | 0.0 | 536 | LEAK – exclude |
| 108 | `pelvic_floor_status` | G | Categorical | Pelvic floor: normal/altered | C 8 (4–6 wk pp) | normal; altered | 3.98 | 2 | LEAK – exclude |
| 109 | `visit8_weight_kg` | G | Continuous | Weight at consultation: 8 (kg) | C 8 (4–6 wk pp) | Plausible numerical value according to… | 0.0 | 652 | LEAK – exclude |
| 110 | `referred_to_mental_health` | G | Binary | Referral to psychology/psychiatry (yes/no) | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 111 | `postpartum_temperature` | G | Continuous | Temperature during postpartum check-up | C 8 (4–6 wk pp) | Plausible numerical value according to… | 0.0 | 21 | LEAK – exclude |
| 112 | `contraceptive_method_in_use` | G | Binary | Do you use contraception (yes/no)? | C 8 (4–6 wk pp) | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 113 | `breastfeeding_4_months` | H | Categorical | Exclusive/mixed/no | 4 months postpartum | exclusive; mixed; artificial | 0.0 | 3 | LEAK – exclude |
| 114 | `potassium_iodide_supplementation_4_months` | H | Binary | Adherence to potassium iodide supplementation during exclusive breas… | 4 months postpartum | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 115 | `weight_4_months_postpartum_kg` | H | Continuous | Maternal weight at postnatal follow-up (kg) | 4 months postpartum | Plausible numerical value according to… | 0.0 | 656 | LEAK – exclude |
| 116 | `breastfeeding_6_months` | H | Categorical | Exclusive/mixed/no | 6 months postpartum | exclusive; mixed; artificial | 0.0 | 3 | LEAK – exclude |
| 117 | `potassium_iodide_supplementation_6_months` | H | Binary | Adherence to potassium iodide supplementation during exclusive breas… | 6 months postpartum | 0; 1 | 0.0 | 2 | LEAK – exclude |
| 118 | `weight_6_months_postpartum_kg` | H | Continuous | Maternal weight at postnatal follow-up (kg) | 6 months postpartum | Plausible numerical value according to… | 0.0 | 645 | LEAK – exclude |
| 119 | `hemoglobin_first_trimester` | C | Continuous | Hemoglobin in the 1st trimester (g/dL) | C 1 (≤12 weeks) | Decimal 5–18 (g/dL) | 0.0 | 61 | A & B |
| 120 | `hemoglobin_second_trimester` | D | Continuous | Hemoglobin in the 2nd trimester (g/dL) | C 3 (~20–24 weeks) | Decimal 5–18 (g/dL) | 0.0 | 63 | B only |
| 121 | `hemoglobin_third_trimester` | E | Continuous | Hemoglobin in the 3rd trimester (g/dL) | C 6 (~34–36 weeks) | Decimal 5–18 (g/dL) | 0.0 | 59 | B only |
| 122 | `postpartum_hemoglobin` | G | Continuous | Hemoglobin in the postpartum period (g/dL) | Postpartum period (~6 weeks) | Decimal 5–18 (g/dL) | 0.0 | 63 | TARGET – exclude |
| 123 | `maternal_age` | C | Continuous | Maternal age in complete years at the time of delivery or birth | Initial consultation | integer 10–55 (years) | 0.0 | 30 | A & B |
| 124 | `delivery_type` | F | Categorical | Type of delivery | Childbirth | vaginal; cesarean section; instrumenta… | 0.0 | 3 | Delivery – exclude (A,B) |
| 125 | `gestational_age_at_delivery_weeks` | F | Continuous | Gestational age at delivery (weeks) | Childbirth | Decimal 20–43 (weeks) | 0.0 | 609 | Delivery – exclude (A,B) |
| 126 | `preterm_birth` | F | Binary | Preterm birth (yes/no) | Childbirth | 0; 1 | 0.0 | 2 | Delivery – exclude (A,B) |
| 127 | `birth_weight_g` | F | Continuous | Birth weight (g) | Childbirth | integer 300–6000 (g) | 0.0 | 1779 | Delivery – exclude (A,B) |
| 128 | `macrosomia` | F | Binary | Fetal/neonatal macrosomia (yes/no) | Childbirth | 0; 1 | 0.0 | 2 | Delivery – exclude (A,B) |
| 129 | `preeclampsia` | F | Binary | Clinical diagnosis of pre-eclampsia (yes/no) | Childbirth / Obstetric hospitalization | 0; 1 | 0.0 | 2 | Delivery label; recompute from 3T inputs for B · from BP+proteinuria |
| 130 | `fetal_growth_restriction` | E | Binary | Intrauterine growth restriction (yes/no) | 3rd trimester / childbirth | 0; 1 | 0.0 | 2 | B only · EFW pct<10 |
| 131 | `total_weight_gain` | E | Continuous | Total weight gain during pregnancy (kg) | End of pregnancy / pre-labor | Decimal -5 to 30 (kg) | 0.0 | 127 | B+ sensitivity analysis only (visit 7, may coincide with delivery) · v7−v1 weight |
| 132 | `postpartum_weight_loss` | G | Continuous | Weight loss from late pregnancy to postpartum (kg) | Postpartum | Decimal 0 to 20 (kg) | 0.0 | 31 | LEAK – exclude |
| 133 | `visit1_date` | C | Date | Date of initial consultation | C 1 (≤12 weeks) | Valid date | 0.0 | 758 | Raw date – drop/convert |
| 134 | `first_trimester_ultrasound_date` | C | Date | Date of the 1st trimester ultrasound | C 1 / ultrasound 1T | Valid date | 0.0 | 742 | Raw date – drop/convert |
| 135 | `gestational_age_at_first_trimester_ultrasound_days` | C | Continuous | Gestational age in days on ultrasound at the 1st trimester. | 1T Ultrasound | 77–95 | 0.0 | 19 | A & B |
| 136 | `previous_hepatitis_B_vaccination` | B | Binary | Prior vaccination against hepatitis B | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 137 | `previous_child_with_NTD` | B | Binary | History of a previous child with a neural tube defect. | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 138 | `family_history_of_NTD` | B | Binary | Family history of neural tube defect | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 139 | `pregestational_diabetes` | B | Binary | Pre-gestational diabetes | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 140 | `epilepsy_on_anticonvulsants` | B | Binary | Epilepsy treated with anticonvulsants | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 141 | `folate_metabolism_disorder` | B | Binary | Folate metabolism disorder | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 142 | `celiac_disease` | B | Binary | Celiac disease | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 143 | `inflammatory_bowel_disease` | B | Binary | Inflammatory bowel disease | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 144 | `methotrexate_use` | B | Binary | Use of methotrexate in the peri-conception period | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 145 | `trimethoprim_use` | B | Binary | Use of trimethoprim in the peri-conception period | C 1 | 0; 1 | 0.0 | 2 | A & B |
| 146 | `high_risk_folic_acid_indication` | C | Binary | Aggregate high-risk criterion for a 5000 µg dose of folic acid. | C 1 | 0; 1 | 0.0 | 2 | A & B · from history+BMI |
| 147 | `visit2_date` | D | Date | Consultation date 2 | C 2 (~16 weeks) | Valid date | 0.0 | 741 | Raw date – drop/convert |
| 148 | `visit3_date` | D | Date | Consultation date 3 | C 3 (~20–22 weeks) | Valid date | 0.0 | 741 | Raw date – drop/convert |
| 149 | `visit4_date` | E | Date | Consultation date 4 | C 4 (~28–30 weeks) | Valid date | 0.0 | 742 | Raw date – drop/convert |
| 150 | `repeated_third_trimester_blood_pressure_systolic` | E | Continuous | Repeated systolic blood pressure in the 3rd trimester | C 4 / reassessment 3T | 80–200 | 0.0 | 651 | B only |
| 151 | `repeated_third_trimester_blood_pressure_diastolic` | E | Continuous | Repeated diastolic blood pressure in the 3rd trimester | C 4 / reassessment 3T | 40–130 | 0.0 | 496 | B only |
| 152 | `third_trimester_24h_proteinuria_mg` | E | Continuous | 24-hour proteinuria in the 3rd trimester (mg/24h) | C 4–6 | 0–5000 | 0.0 | 1727 | B only |
| 153 | `visit5_date` | E | Date | Consultation date 5 | C 5 (~32 weeks) | Valid date | 0.0 | 738 | Raw date – drop/convert |
| 154 | `estimated_fetal_weight_third_trimester_percentile` | E | Ordinal | Percentile of fetal weight estimate in the 3rd trimester | C 5 (~32 weeks) | 1–99 | 0.0 | 89 | B only |
| 155 | `gestational_hypertension` | E | Binary | Gestational hypertension resulting from repeatedly elevated blood pr… | C 4–6 / final diagnosis | 0; 1 | 0.0 | 2 | B only · from BP+proteinuria |
| 156 | `visit6_date` | E | Date | Consultation date 6 | C 6 (~34–36 weeks) | Valid date | 0.0 | 744 | Raw date – drop/convert |
| 157 | `visit7_date` | E | Date | Consultation date 7 / term / admission | C 7 (36–40 weeks or delivery) | Valid date | 0.0 | 750 | Raw date – drop/convert |
| 158 | `delivery_date` | F | Date | Due date | Childbirth | Valid date | 0.0 | 752 | Delivery – exclude (A,B) |
| 159 | `labor_induction` | F | Binary | Induction of labor | Childbirth | 0; 1 | 0.0 | 2 | Delivery – exclude (A,B) |
| 160 | `visit8_date` | G | Date | Date of postpartum check-up | C 8 (4–6 weeks postpartum) | Valid date | 0.0 | 756 | LEAK – exclude |
| 161 | `date_4_months_postpartum` | H | Date | Follow-up date 4 months postpartum | 4-month follow-up | Valid date | 0.0 | 758 | LEAK – exclude |
| 162 | `date_6_months_postpartum` | H | Date | Follow-up date 6 months postpartum | 6-month follow-up | Valid date | 0.0 | 759 | LEAK – exclude |

---

## 4. Target Analysis

### 4.1 Independent verification

`postpartum_anemia_derived = 1 if postpartum_hemoglobin < 10.0 g/dL, else 0`

| | Count | % |
|---|---|---|
| Anemic (1) | **989** | **19.78%** |
| Non-anemic (0) | **4,011** | **80.22%** |
| Agreement with the existing `postpartum_anemia` column | **5,000 / 5,000 (100%)** | confusion table: 4,011 / 0 / 0 / 989 |

The existing column is exactly the rule written in the dictionary (`1 if postpartum_hemoglobin < 10 g/dL`), and it matches `Anemia_puerperium = 19.78` in `validation_summary`. **Recommendation:** build the target from `postpartum_hemoglobin` in code (one documented constant `HB_THRESHOLD = 10.0`, strict `<`), then drop both T3 columns from the inputs.

### 4.2 Boundary and severity

- **149 women have exactly 10.0 g/dL** and are labelled non-anemic (strict `<`). 135 have 9.9 g/dL.
- **1,376 women (27.5%) are within ±0.5 g/dL of the threshold (9.5–10.4).** Because Hb is rounded to 0.1 g/dL and lab measurement error is usually a few tenths of a g/dL, many labels near the threshold are effectively uncertain. This will limit the accuracy any model can reach and will produce false negatives near 10.0.
- Severity among the anemic: 7.0–7.9 g/dL = 2 · 8.0–8.9 = 119 · 9.0–9.9 = 868. **88% of positive cases are mild (9.0–9.9 g/dL).**

### 4.3 Class distribution and split implications

- Imbalance ratio ≈ 1 : 4.06. This is moderate, not extreme: stratification is enough, and SMOTE-type oversampling is not required.
- Stratified 75:25 split → train ≈ 3,750 (≈ 742 anemic), test ≈ 1,250 (≈ 247 anemic).
- A Dummy "most frequent" classifier would score 80.2% accuracy with 0% recall. **Accuracy alone is not meaningful** here; recall, F1, ROC-AUC and the confusion matrix must lead the comparison.

---

## 5. Clinical Interpretation of the Data

### 5.1 What drives the target (descriptive associations only, no modelling)

Every column was tested against the target (point-biserial r / Mann-Whitney AUC for numbers, chi-square / Cramér's V for categories):

| Variable | Time | Association with postpartum anemia |
|---|---|---|
| hemoglobin_third_trimester | T2 (34–36 wk) | r = −0.546; **single-variable AUC 0.916** |
| min(Hb T1, T2, T3) | T0–T2 | AUC 0.904 |
| hemoglobin_second_trimester | T1 | r = −0.525; AUC 0.891 |
| hemoglobin_first_trimester | T0 | r = −0.500; AUC 0.866 |
| anemia_third / second / first_trimester flags | T2 / T1 / T0 | r = 0.49 / 0.43 / 0.33 |
| **delivery_type** | delivery | Cramér's V = 0.142 (strongest non-Hb variable) |
| Bishop_score | Consultation 7 | r = −0.089 (an indirect signal of delivery type — §7.4) |
| EPDS_score | postpartum | r = 0.089 (postpartum — leakage) |
| *all other ~140 variables* | — | \|r\| ≤ 0.04; most p > 0.05 |

Hemoglobin correlations: Hb T1–T2 0.943, T2–T3 0.954, T1–T3 0.897; **postpartum Hb vs T1/T2/T3 = 0.770 / 0.822 / 0.860.**

Anemia rate by delivery mode, holding Hb T3 roughly constant:

| Hb T3 band | Vaginal | Assisted vaginal | Cesarean |
|---|---|---|---|
| ≤ 10.5 | 70.7% | 78.0% | 89.7% |
| 10.5–11.0 | 31.1% | 49.2% | 58.7% |
| 11.0–11.5 | 7.3% | 11.0% | 25.7% |
| 11.5–12.0 | 0.6% | 4.3% | 4.7% |
| > 12.0 | 0.0% | 0.0% | 0.7% |

Mean Hb drop from T3 to postpartum: vaginal 0.61, assisted 0.82, **cesarean 1.00 g/dL**. Overall anemia rate: vaginal 15.7%, assisted 20.4%, cesarean 28.3%.

**Interpretation.** In this synthetic data, postpartum Hb appears to be generated essentially as (late-pregnancy Hb) − (a drop that depends on delivery mode) + noise. Clinically this makes sense, since antenatal anemia and delivery blood loss are the main known causes. However:
- **46.1% of anemic women (456 / 989) had no antenatal anemia flag** at any trimester. A model that only reproduces existing antenatal-anemia flags would miss half the cases. The continuous Hb value (not the flag) and the T1→T3 trend are what matter.
- Almost no other clinical variable carries signal. Expected outcome: the five algorithms will perform similarly, the Logistic Regression will be hard to beat, and feature importance will be dominated by hemoglobin. This is a property of the generator, not evidence about real biology (§9).
- Example of how strong Hb T3 is on its own (descriptive): flagging Hb T3 < 11.0 gives sensitivity 0.79 / specificity 0.86; < 11.5 gives 0.96 / 0.66. Any trained model should be compared against this simple clinical rule as well as against the Dummy baseline.

### 5.2 Clinical caveats

- Antenatal anemia thresholds in the data (11.0 g/dL in T1; 10.5 g/dL in T2/T3) match commonly used trimester-specific cut-offs.
- The target is anemia at **4–6 weeks postpartum** (Consultation 8), not immediately after delivery. Postpartum anemia definitions vary between guidelines and with time since delivery. The 10.0 g/dL threshold is CARE's requirement and the dataset's own rule, and identifies moderate rather than mild anemia at that time point.
- **Clinically important variables that are not in the dataset:** delivery blood loss / postpartum hemorrhage, transfusion, ferritin / iron studies, iron supplementation, parity, multiple pregnancy, socioeconomic status and diet. Real postpartum anemia depends heavily on delivery blood loss and iron stores. Their absence limits how clinically valid the model can be.

---

## 6. Missing-Value Analysis

### 6.1 Inventory and mechanism

| Column | Missing | % | Mechanism (checked) | Category |
|---|---|---|---|---|
| rubella_second_trimester | 4,598 | 91.96 | **Structural**: tested only if rubella T1 = 0 (402 tested, 100% match); all tested = 0 | D |
| HBsAg_third_trimester | 4,336 | 86.72 | **Structural**: tested only if not vaccinated and HBsAg T1 negative (664 tested, 0 exceptions) | E |
| preconception_consultation_date | 3,624 | 72.48 | **Structural**: present iff preconception visit = 1 (exact) | B |
| toxoplasmosis_third_trimester | 1,555 | 31.10 | **Structural**: tested only if toxo T2 = 0 (missing for 1,526 immune-at-T1 + 29 who seroconverted at T2) | E |
| toxoplasmosis_second_trimester | 1,526 | 30.52 | **Structural**: tested only if toxo T1 = 0 (exact) | D |
| folic_acid_dose | 405 | 8.10 | **Structural**: missing iff folic acid not started (exact); 77 high-risk women never started | C |
| AUDIT_result | 335 | 6.70 | **Random (MCAR)**: anemia rate 17.9% vs 19.9% observed; unrelated to delivery type | D |
| uterine_fundal_height_postpartum | 262 | 5.24 | Random (MCAR) | G (excluded anyway) |
| cervical_cytology_status | 257 | 5.14 | Random (MCAR); "not_performed" is a separate category | C |
| pelvic_floor_status | 199 | 3.98 | Random (MCAR) | G (excluded anyway) |
| OGTT_fasting / 1h / 2h_glucose | 93 each | 1.86 | **Structural**: OGTT skipped iff first-trimester fasting glucose ≥ 92 (all 93; those women are already diagnosed with gestational diabetes) | E |

The four randomly missing columns overlap only slightly (9–25 rows per pair), consistent with independent random missingness. **No hemoglobin value, no target value and no delivery variable is missing.**

### 6.2 Recommended treatment (not implemented)

| Group | Recommendation |
|---|---|
| `rubella_second_trimester` | Drop (constant when present) |
| `toxoplasmosis_*`, `HBsAg_third_trimester` (structural) | Either drop (no association with target, \|r\| ≤ 0.035) or recode to a 3-level category *not tested / negative / positive*. **Never impute with a mean or mode** — "not tested" carries meaning. |
| `folic_acid_dose` | Drop (equivalent to `high_risk_folic_acid_indication` + `folic_acid_started`); if kept, missing → 0 µg/day ("not started"), not imputed |
| OGTT values | Keep `OGTT_performed` / `referred_to_gestational_diabetes_clinic`; for the raw OGTT values use a median imputer + missing-indicator **inside the pipeline**, or omit them (no signal: \|r\| ≤ 0.012) |
| `AUDIT_result`, `cervical_cytology_status` (random) | Imputer inside the pipeline: most frequent value, or an explicit "missing" category for the cytology column |
| `preconception_consultation_date` | Drop (raw date); keep `preconception_consultation_recorded` |
| Postpartum columns with missing values | Not relevant: excluded as leakage |
| **Rule** | All imputers are fitted **inside each cross-validation fold** (sklearn `Pipeline` / `ColumnTransformer`), never on the full data before the split |

### 6.3 Missingness as a predictor

None of the random-missingness indicators is associated with the target. Missing-indicators therefore add complexity without value, except where structural missingness carries clinical meaning (OGTT skipped = early gestational diabetes).

### 6.4 Problem with the workbook's `missingness` sheet

The sheet uses an **older naming scheme** (e.g., `GBS_resultado`, `ATB_profilaxia_parto`, `Hb_puerperium`, `Date_preconception_visit`). It reports **0% missing for the four structurally missing serology columns**, which in the data are 30–92% missing. Its non-zero figures (preconception 72.48, folic acid 8.10, AUDIT 6.70, fundal height 5.24, cytology 5.14, pelvic floor 3.98, OGTT 1.86) do match. **Treat this sheet as outdated; rely on the data itself.** The README also lists a `corrected_violations` sheet and CSV exports that are not in the workbook.

---

## 7. Leakage Investigation

### 7.1 Must always be excluded (any prediction time) — 37 columns

| Group | Columns | Reason |
|---|---|---|
| **Target** | `postpartum_hemoglobin`, `postpartum_anemia` | The target itself |
| **Postpartum clinical measurements (G)** | `postpartum_blood_pressure_systolic`, `postpartum_blood_pressure_diastolic`, `postpartum_temperature`, `visit8_weight_kg`, `uterine_fundal_height_postpartum`, `lochia_normal`, `scar_healing_normal`, `pelvic_floor_status` | Measured at the same visit as the target |
| **Postpartum psychosocial / care (G)** | `EPDS_score`, `EPDS_ge_12`, `referred_to_mental_health`, `Goodwin_score_visit8`, `Goodwin_risk_visit8`, `breastfeeding_postpartum`, `contraceptive_method`, `contraceptive_method_in_use`, `potassium_iodide_supplementation_visit8` | Same visit. **EPDS is associated with the target** (r = 0.089, p < 10⁻⁹; higher in anemic women within every delivery type) — a direct leak |
| **Calculated from postpartum measurements** | `postpartum_weight_loss` (= visit 7 − visit 8 weight), `postpartum_anemia`, `EPDS_ge_12`, `contraceptive_method_in_use`, `Goodwin_risk_visit8` | Derived from T3 values |
| **Postpartum date (G)** | `visit8_date` | Equals delivery + 28–42 days → reveals the delivery date |
| **Follow-up (H)** | `breastfeeding_4_months`, `breastfeeding_6_months`, `potassium_iodide_supplementation_4_months`, `…_6_months`, `weight_4_months_postpartum_kg`, `weight_6_months_postpartum_kg`, `date_4_months_postpartum`, `date_6_months_postpartum` | After the target |
| **Delivery (F)** | `delivery_type`, `labor_induction`, `delivery_date`, `gestational_age_at_delivery_weeks`, `preterm_birth`, `birth_weight_g`, `macrosomia` | Not known before delivery (see §7.3) |
| **Identifier** | `patient_id` | No clinical meaning |

(37 = 2 target + 19 other postpartum + 8 follow-up + 7 delivery + 1 ID. `preeclampsia` is handled separately in §7.3. Column accounting: 37 always excluded + 22 excluded for other reasons (§7.2) + 42 usable in A & B + 60 usable in B only + 1 pre-eclampsia = 162. The per-column status is in the §3 table.)

### 7.2 Excluded for non-leakage reasons — 22 columns

8 constant columns, 2 duplicate columns, and 12 raw date columns that belong to pregnancy-time categories (B–E). Dates should not be inputs: the calendar date has no clinical meaning, and it can leak indirectly (see §7.5). If timing matters, derive *gestational age at visit* from LMP instead.

### 7.3 Delivery-related variables: available before delivery or not?

| Variable | Dictionary time | Available before delivery? | Recommendation |
|---|---|---|---|
| `delivery_type` | Childbirth | **No.** A planned cesarean is sometimes known (121 of 152 breech babies were delivered by cesarean), but the dataset does not record planned vs emergency | Exclude from Scenarios A and B. It is the strongest non-Hb predictor, so including it would inflate performance at a prediction time where it isn't known |
| `labor_induction` | Childbirth | Decided late (sometimes at term) | Exclude |
| `gestational_age_at_delivery_weeks`, `preterm_birth`, `delivery_date` | Childbirth | No | Exclude |
| `birth_weight_g`, `macrosomia` | Childbirth | No (the antenatal estimate, `estimated_fetal_weight_third_trimester`, is available) | Exclude; use the estimated fetal weight |
| `preeclampsia` | "Childbirth / Obstetric hospitalization" | **Partly.** Calculated *entirely* from week-29 BP + repeated 3T BP + 24-h proteinuria (verified: 0 violations), all measured by Consultation 6. The rule uses only data from before delivery, but the dictionary labels it a delivery-time diagnosis | Scenario B: **recompute it from the pre-delivery inputs** (or use those inputs directly) rather than trusting the column. Scenario A: exclude |
| `fetal_growth_restriction` | "3rd trimester / childbirth" | Yes — from the 32-week fetal-weight percentile < 10 (0 violations) | Scenario B only |
| `gestational_hypertension` | "Consultation 4–6 / final diagnosis" | Yes — same inputs as pre-eclampsia | Scenario B only |
| `total_weight_gain` | "End of pregnancy / pre-labour" | Equal to visit 7 − visit 1 weight; visit 7 is the delivery day for 15.4% of women | Use visit 6 − visit 1 weight instead (§7.4) |

### 7.4 Third-trimester variables that need care (not automatically safe)

**Consultation 7 ("term 36–40 weeks / delivery")** happens on the delivery day for **772 women (15.4%)** — mostly preterm (233 of 250 preterm births). Its variables — `Bishop_score`, `fetal_presentation`, `visit7_weight_kg`, `referral_hospital_consultation`, `instructed_on_fetal_movement_counting`, `potassium_iodide_supplementation_visit7`, `intrapartum_antibiotic_prophylaxis` (= GBS), `total_weight_gain` — are therefore sometimes recorded at the delivery admission.

**`Bishop_score` acts as a stand-in for delivery mode** (indirect leakage): its mean is 7.5 for spontaneous vaginal births, 7.3 for assisted, and **2.46 for cesareans without induction**. A low Bishop score therefore largely means "this woman will have / had a cesarean". It most likely reflects how the generator created the data (Bishop score drawn conditional on the delivery outcome), and it brings delivery information into a pre-delivery model.

**Recommendation:** Scenario B's prediction point is **completion of Consultation 6 (34–36 weeks, when Hb T2 is drawn)**. Consultation 7 variables are excluded from the primary model and tried only in a labelled sensitivity analysis. `intrapartum_antibiotic_prophylaxis` is redundant with `GBS_result` in any case.

### 7.5 Indirect leakage through dates

- `visit7_date` = `delivery_date` for 15.4% of women; `visit8_date`, `date_4_months_postpartum` and `date_6_months_postpartum` are all delivery date + a fixed window. Any of these, combined with LMP, reconstructs gestational age at delivery and preterm birth.
- `delivery_date − last_menstrual_period` reproduces `gestational_age_at_delivery_weeks` to within ±0.08 weeks.
- **Rule:** no raw date is used as an input. The only date-derived inputs allowed are gestational age at each pre-cutoff visit, computed from LMP.

### 7.6 Leakage controls for the pipeline

1. A schema file listing every allowed column and its time category; anything not explicitly allowed is rejected.
2. An automated test: no column from F, G or H (or derived from them) can enter `X`; the target is built, then both T3 columns are dropped before the split.
3. All imputation, encoding and scaling is fitted inside cross-validation folds.
4. Hyperparameters and the decision threshold are chosen on cross-validation results from the training set only; the test set is used once.

---

## 8. Prediction-Time Recommendation

### 8.1 Available inputs per scenario (after dropping IDs, constants, duplicates and raw dates)

| | **Scenario A — after the first trimester** | **Scenario B — after the third trimester, before delivery** |
|---|---|---|
| Prediction point | After Consultation 1 + 1T ultrasound (≈ 13 weeks) | After Consultation 6 (34–36 weeks), before labour |
| Categories allowed | B + C | B + C + D + E (Consultations 4–6) |
| Candidate columns (before removing redundant ones) | **42** | **95** + recomputed pre-eclampsia (+7 Consultation 7 columns for sensitivity analysis only) |
| Hemoglobin inputs | Hb T1 only | Hb T1, T2, T3 (+ trend) |
| Best single-variable AUC (descriptive) | Hb T1: **0.866** | Hb T3: **0.916** |
| Other signal | Essentially none (\|r\| ≤ 0.03) | Essentially none apart from Hb |
| Time to delivery for intervention | ~27 weeks | ~0–52 days (median 29) |
| Fits CARE's "T0–T2 inputs" requirement | **No** — uses T0 only | **Yes** |
| Main risks | Weaker discrimination; many false negatives among women whose Hb falls later in pregnancy | Must strictly exclude Consultation 7 / delivery variables; less time for oral iron |

**Scenario A inputs:** maternal age, height, weight, BMI, blood group, RhD, lifestyle (tobacco, alcohol, other substances, intimate-partner violence), medical history (diabetes, celiac, IBD, epilepsy, folate disorder, methotrexate/trimethoprim, NTD history, hepatitis B vaccination), preconception visit, folic acid/potassium iodide start, first-trimester labs (Hb T1, fasting glucose, serologies, Coombs, cytology), first-trimester screening (PAPP-A, β-hCG, nuchal translucency, combined risk), week-6 BP, gestational age at ultrasound.

**Scenario B adds:** Hb T2 and Hb T3; weights at visits 2–6; BP at weeks 16 and 29 + repeated 3T BP; proteinuria; OGTT and gestational-diabetes referral; 2T/3T fetal measurements and estimated fetal weight + percentile; anatomy scan; Goodwin scores at visits 3–6; potassium iodide adherence at visits 2–6; AUDIT; repeat serologies; GBS; indirect Coombs at 28–30 wk; derived gestational hypertension, pre-eclampsia (recomputed) and growth restriction.

### 8.2 Recommendation: **Scenario B, anchored at completion of Consultation 6 (34–36 weeks)**

> **DECISION (2026-12-05): Scenario B APPROVED by the project owner** as CARE's primary prediction time. Inputs are limited to categories B, C, D and E (Consultations 4–6). Delivery (F), postpartum (G) and follow-up (H) variables are excluded. Consultation 7 variables are reserved for a sensitivity analysis.

Justification:
1. **It matches the CARE specification** ("pregnancy-related measurements from T0–T2"). Scenario A would throw away T1 and T2 by design.
2. **It has the strongest signal.** Hb T3 alone reaches AUC 0.916 vs 0.866 for Hb T1, and the T1→T3 trajectory captures women who become anemic later in pregnancy (46% of postpartum-anemic women had no antenatal anemia flag).
3. **It is still actionable.** About a month before delivery, a high-risk result can trigger IV iron (which works faster than oral), planning for hemorrhage risk, cross-match readiness, and a scheduled early postpartum Hb check.
4. **It excludes delivery information**, keeping the model honest about what is known at the prediction moment.

**Proposed extensions (for approval, not part of the primary model):**
- *Scenario A as a secondary, early-screening model* — reported separately, if an early warning at ~13 weeks has clinical value.
- *Sensitivity analysis B+* — Scenario B + Consultation 7 variables, to measure how much they add (and whether Bishop score leaks).
- *Scenario C (after delivery, before discharge)* — adds `delivery_type`, induction, gestational age at delivery and birth weight. Clinically meaningful (deciding on iron at discharge), but it is a **different prediction time** and must never be mixed with B.

---

## 9. Synthetic-Data Limitations

### 9.1 What the workbook itself says

- **README / generation_rules:** 5,000 independent synthetic trajectories, "unrelated to real data", fixed random seed. Many variables are calculated directly from others by stated rules (BMI, due date, anemia flags, gestational diabetes, hypertension/pre-eclampsia, growth restriction/macrosomia/prematurity). Weight gain "always within the recommended range"; postpartum weight loss "always between 5 and 8 kg". Missing data deliberately placed only in "non-critical" variables.
- **clinical_assumptions:** prevalences are "plausible" but "not calibrated to a specific real population"; fetal measurements are linear approximations; pre-eclampsia is simplified (no organ-dysfunction criteria); growth restriction defined only by percentile.
- **validation_summary:** after **110 regenerations per hard violation**, the final count of rule violations is 0 → records were redrawn until they satisfied every rule.
- **validation_standards:** only 13 expected relationships were checked (e.g., gestational diabetes by BMI ≥ 30: 9.69% vs 4.74%; prematurity by any anemia: 8.33% vs 4.36%). **None checks the drivers of postpartum hemoglobin.**
- **limitations:** "should not be used for clinical inference, institutional benchmarking or real causal estimation"; simplified fetal curves; simplified pre-eclampsia; social factors not modelled; Coombs causes not auditable; simplified combined first-trimester risk.

### 9.2 Additional limitations found by inspecting the data

1. **How hemoglobin was generated is undocumented.** The generation rules say only that anemia flags are calculated from Hb; they do not say how the Hb trajectory or the postpartum drop was generated. The data shows postpartum Hb ≈ f(Hb T3, delivery mode) + noise, with near-zero association with everything else.
2. **Almost all variables carry no signal.** Clinically plausible risk factors (BMI, gestational diabetes, pre-eclampsia, smoking, IBD/celiac, potassium iodide adherence, maternal age) show no relationship with postpartum anemia (\|r\| ≤ 0.04). A model will "learn" that only Hb matters — a property of the generator, not a clinical finding.
3. **Key real-world causes are absent** (delivery blood loss/hemorrhage, ferritin, iron therapy, parity, twins, socioeconomic factors).
4. **Clean, bounded distributions.** No outliers, typos or unit errors. Values are clipped to rule-based ranges, and records were redrawn until they passed all rules. Real data will be noisier and models will perform worse on it.
5. **Rounding to 0.1 g/dL plus a hard threshold** → 27.5% of labels lie within ±0.5 g/dL of 10.0.
6. **Unrealistic perfect relationships** (identical HIV T1/T3; IAP ≡ GBS; constant fetal heartbeat). Some "time-point" columns are copies, not repeated measurements.
7. **Indirect leakage built into the generator** (Bishop score ↔ delivery mode; EPDS ↔ postpartum anemia).

### 9.3 Consequences for CARE

| Aspect | Effect |
|---|---|
| **Model validity** | Performance numbers measure how well a model recovers the generator's rules, not clinical performance. Expect high ROC-AUC (≥ 0.9 is plausible) that **will not carry over** to real patients. |
| **Generalisation** | External validity cannot be established from this dataset. The five-algorithm comparison is valid only *within* this synthetic population. The tuned decision threshold is also specific to this synthetic data. |
| **Algorithm comparison** | Because the signal is almost linear and concentrated in a few continuous Hb values, Logistic Regression is likely to match or beat the tree ensembles. That is a valid finding for this data, but not a general one. |
| **Explainability** | Feature importance will rank hemoglobin first and almost everything else near zero. It must be presented as "what the synthetic generator encoded", not as clinical risk factors. Collinear Hb and weight values will make importance unstable across folds. |
| **Clinical interpretation** | No causal or clinical claims. The system is a **methodological prototype**: the pipeline, leakage controls, evaluation and backend can be reused once real data is available, but the trained models cannot. |
| **Reporting** | Every metric, figure and API response should carry a "Trained on synthetic data – not for clinical use." disclaimer. |

---

## 10. Recommended ML Pipeline (design only — for approval)

```
Excel (read-only)
 └─ 1. Load sheet `dataset_en`; check 5,000 × 162; validate against the schema (actual category labels, §2.4)
 └─ 2. Build target: y = 1[postpartum_hemoglobin < 10.0]; check against postpartum_anemia (must be 100% equal)
 └─ 3. Drop: target columns, every F/G/H column, patient_id, raw dates, constants, duplicates
 └─ 4. Choose the scenario's allowed columns (primary = Scenario B, cut-off at Consultation 6)
 └─ 5. Leakage assertion test (fails the run if any disallowed column remains)
 └─ 6. Stratified 75:25 split, fixed seed (≈ 3,750 / 1,250; ≈ 742 / 247 positives); save the split indices
 └─ 7. Pipeline per algorithm (fitted inside cross-validation only):
        ColumnTransformer
          numeric: median imputer (+ indicator where structural) → StandardScaler (needed for LR)
          binary: pass-through / most-frequent imputer
          categorical (cytology, Goodwin risk, combined risk, blood group, presentation…): most-frequent or "missing" → OneHotEncoder(handle_unknown="ignore")
          structural serologies: 3-level category or dropped
        + optional engineered features (also fitted inside CV): Hb T3 − Hb T1 (trend), min antenatal Hb,
          visit 6 − visit 1 weight gain, gestational age at each visit (from LMP), mean arterial pressure
        + redundancy pruning: keep raw values *or* their derived flags, not both; one weight + gain rather than 6 weights
 └─ 8. Five algorithms: Dummy, Logistic Regression, Decision Tree, Random Forest, Bagging (no others)
 └─ 9. Tuning: GridSearchCV / RandomizedSearchCV with RepeatedStratifiedKFold (e.g., 5 folds × 5 repeats) on the training split only;
        refit on ROC-AUC or a recall-focused score (F2 / recall with a precision floor) — to be decided
 └─ 10. Threshold: choose the operating threshold from out-of-fold predicted probabilities (training data only)
 └─ 11. Test evaluation (once): accuracy, precision, recall, F1, ROC-AUC (+ specificity, NPV, PR-AUC, Brier score),
         confusion matrix per model, ROC/PR curves; compare with Dummy and with the simple "Hb T3 < 11.0" rule
 └─ 12. False-negative analysis: Hb distribution of FNs (expected to cluster at 10.0–10.4 g/dL and Hb T3 ≥ 11), FNs by delivery type,
         threshold sweep, overlap of FNs between models
 └─ 13. Explainability: LR standardized coefficients / odds ratios; DT rules; permutation importance for RF and Bagging; (optional SHAP)
 └─ 14. Save: joblib pipelines + metadata (feature list, scenario, threshold, sklearn version, data hash, metrics)
```

---

## 11. Unresolved Questions (for approval before preprocessing)

1. ~~**Prediction time.** Approve Scenario B anchored at Consultation 6 (34–36 weeks) as primary?~~ **Resolved 2026-12-05: Scenario B approved.** Still open: Should Scenario A be built as a secondary early-screening model, and Scenario C (after delivery, with `delivery_type`) as a separate model?
2. **T0–T3 mapping.** Confirm T0 = first trimester (Consultation 1), T1 = second trimester (Consultation 3), T2 = third trimester (Consultation 6), T3 = postpartum (Consultation 8).
3. **Consultation 7.** Approve excluding Consultation 7 variables (Bishop score, presentation, visit 7 weight, referral, counselling, KI adherence at visit 7, total weight gain) from the primary model because 15.4% coincide with delivery and Bishop score encodes delivery mode?
4. **Pre-eclampsia / gestational hypertension / growth restriction.** Use the dataset's diagnosis columns, or recompute them from their pre-delivery inputs (recommended), or use only the raw inputs?
5. **Threshold edge.** Keep strict `< 10.0` (149 women at exactly 10.0 g/dL labelled non-anemic)? This is the dataset's rule and CARE's spec.
6. **Optimisation target.** Which metric selects hyperparameters: ROC-AUC, recall, F2, or recall at a minimum precision? This determines the false-negative trade-off.
7. **Feature engineering.** Allow derived trajectory features (Hb trend, minimum Hb, gestational-age-at-visit) in addition to the raw columns?
8. **Redundant variables.** Approve dropping the derived anemia flags (keeping continuous Hb), and keeping one baseline weight + gain instead of all weight measurements?
9. **Structural missingness.** Drop the conditional serology repeats (recommended — no signal) or keep them as "not tested / negative / positive"?
10. **Comparison rule.** Add the simple clinical rule "Hb T3 < 11.0 g/dL" as a reference point alongside the Dummy classifier? (It is a comparison, not an extra algorithm.)
11. **Real data.** Is real clinical data expected later? This decides whether the pipeline should be designed to be retrained on it, and which missing variables (blood loss, ferritin, parity) the schema should reserve.
12. **Disclaimer.** Agree that all outputs and the backend carry a "Trained on synthetic data – not for clinical use." notice.

---

## 12. Approved Dataset Architecture (decided 2026-12-05)

The project owner approved Scenario B and told us to apply the report's recommendations to all remaining open questions. This section is the definition that preprocessing (Phase 3) must implement.

### 12.1 Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Prediction time | **Scenario B**: after Consultation 6 (34–36 weeks), before delivery. Scenarios A and C are **not built now** (possible future extensions). |
| 2 | T0–T3 mapping | T0 = first trimester (Consultation 1) · T1 = second trimester (Consultation 3) · T2 = third trimester (Consultation 6) · T3 = postpartum (Consultation 8) |
| 3 | Consultation 7 | Excluded from the primary model; tried only in a separate, labelled sensitivity analysis |
| 4 | Pre-eclampsia / gestational hypertension / growth restriction | The dataset's columns are dropped; the three flags are **recalculated from pre-delivery inputs** inside the pipeline |
| 5 | Threshold edge | Strict `postpartum_hemoglobin < 10.0` (10.0 g/dL = non-anemic) |
| 6 | Tuning metric | **ROC-AUC chooses the hyperparameters** (it does not depend on a threshold). The false-negative trade-off is then set by choosing the **decision threshold** from out-of-fold training probabilities, aiming for **recall ≥ 0.90** for the anemic class. Precision, specificity and F1 are reported at that threshold. *The 0.90 recall target is a default — change it if you want a different clinical trade-off.* |
| 7 | Engineered features | Allowed (list in §12.3). Gestational age at each visit is **not** added: visit timing is fixed by the study design (2–5-week windows), and dates are excluded. |
| 8 | Redundant variables | Keep continuous Hb, drop the yes/no anemia flags; keep BMI + weight gain instead of the 10 weight columns; keep Goodwin scores, drop the Goodwin risk categories |
| 9 | Conditional infection re-tests | Dropped (`toxoplasmosis_second/third_trimester`, `HBsAg_third_trimester`; `rubella_second_trimester` is constant) |
| 10 | Reference rule | "Hb T3 < 11.0 g/dL" is reported next to the Dummy classifier as a clinical comparison (not a sixth algorithm) |
| 11 | Real data | The pipeline is schema-driven and can be retrained. Placeholders for blood loss, ferritin and parity are documented but not used. |
| 12 | Disclaimer | All outputs and backend responses carry "Trained on synthetic data – not for clinical use." |

### 12.2 Raw input columns — 71 (3 + 12 + 25 + 12 + 19)

| Group | Columns |
|---|---|
| **Hemoglobin (3)** | `hemoglobin_first_trimester`, `hemoglobin_second_trimester`, `hemoglobin_third_trimester` |
| **Pre-pregnancy history (12)** | `preconception_consultation_recorded`, `previous_hepatitis_B_vaccination`, `previous_child_with_NTD`, `family_history_of_NTD`, `pregestational_diabetes`, `epilepsy_on_anticonvulsants`, `folate_metabolism_disorder`, `celiac_disease`, `inflammatory_bowel_disease`, `methotrexate_use`, `trimethoprim_use`, `high_risk_folic_acid_indication` |
| **First trimester (25)** | `maternal_age`, `bmi`, `blood_group`, `RhD`, `tobacco_use`, `alcohol_use`, `other_psychoactive_substance_use`, `intimate_partner_violence`, `folic_acid_started`, `folic_acid_stopped`, `potassium_iodide_started`, `fasting_glucose`, `HBsAg_first_trimester`, `HIV1_HIV2_antibodies_first_trimester`, `rubella_first_trimester`, `toxoplasmosis_first_trimester`, `indirect_coombs_first_trimester`, `cervical_cytology_status`, `blood_pressure_week6_systolic`, `blood_pressure_week6_diastolic`, `PAPP_A`, `beta_hCG`, `nuchal_translucency_value`, `combined_screening_risk`, `gestational_age_at_first_trimester_ultrasound_days` |
| **Second trimester (12)** | `blood_pressure_week16_systolic`, `blood_pressure_week16_diastolic`, `potassium_iodide_supplementation_visit2`, `potassium_iodide_supplementation_visit3`, `AUDIT_result`, `Goodwin_score_visit3`, `abdominal_circumference_second_trimester`, `biparietal_diameter_second_trimester`, `femur_length_second_trimester`, `head_circumference_second_trimester`, `second_trimester_biometry`, `second_trimester_anatomy_scan` |
| **Third trimester, Consultations 4–6 (19)** | `blood_pressure_week29_systolic`, `blood_pressure_week29_diastolic`, `repeated_third_trimester_blood_pressure_systolic`, `repeated_third_trimester_blood_pressure_diastolic`, `third_trimester_24h_proteinuria_mg`, `referred_to_gestational_diabetes_clinic`, `indirect_coombs_second_trimester`, `GBS_result`, `Goodwin_score_visit4`, `Goodwin_score_visit5`, `Goodwin_score_visit6`, `potassium_iodide_supplementation_visit4`, `potassium_iodide_supplementation_visit5`, `potassium_iodide_supplementation_visit6`, `estimated_fetal_weight_third_trimester`, `estimated_fetal_weight_third_trimester_percentile`, `abdominal_circumference_third_trimester`, `head_circumference_third_trimester`, `femur_length_third_trimester` |

Types: 4 categorical (`blood_group`, `cervical_cytology_status`, `combined_screening_risk`, `second_trimester_anatomy_scan`); the rest are binary or numeric. Only two kept columns have missing values: `cervical_cytology_status` (5.14%, random → explicit "missing" category) and `AUDIT_result` (6.70%, random → most-frequent imputer). Both are fitted inside cross-validation folds.

### 12.3 Engineered features — 6 (calculated inside the pipeline from pre-delivery data only)

| Feature | Definition | Source columns (used only to calculate) |
|---|---|---|
| `hb_trend_t2_minus_t0` | Hb T3 − Hb T1 (g/dL) | hemoglobin T1, T3 |
| `hb_min_antenatal` | min(Hb T1, Hb T2, Hb T3) | hemoglobin T1–T3 |
| `weight_gain_to_visit6` | visit6_weight_kg − visit1_weight_kg | visit 1 & 6 weights (not passed to the model) |
| `preeclampsia_pre_delivery` | both week-29 and repeated 3T BP elevated (SBP ≥ 140 or DBP ≥ 90) **and** proteinuria ≥ 300 mg/24h | BP week 29, repeated BP, proteinuria — matches the dataset's column (0 differences) |
| `gestational_hypertension_pre_delivery` | both BPs elevated **and** proteinuria < 300 | same |
| `fetal_growth_restriction_pre_delivery` | EFW percentile < 10 | EFW percentile |

**Model input: 71 raw + 6 engineered = 77 features.**

### 12.4 Excluded — 91 columns (from the 162)

- 37 always excluded: target, postpartum, follow-up, delivery, ID (§7.1)
- 22 excluded for data reasons: 8 constant, 2 duplicate, 12 raw dates (§7.2)
- 1 `preeclampsia` column (replaced by the recalculated feature)
- 7 Consultation 7 columns (sensitivity analysis only)
- 24 redundant columns (decisions 4, 8, 9): 3 anemia flags, 4 Goodwin risk categories, 6 visit weights + height (BMI kept), `folic_acid_dose`, 3 conditional re-tests, 3 raw OGTT values, `OGTT_performed`, `gestational_hypertension`, `fetal_growth_restriction` *(the last two replaced by recalculated features)*

37 + 22 + 1 + 7 + 24 = 91; 162 − 91 = 71 ✓
