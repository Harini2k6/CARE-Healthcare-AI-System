"""Feature schema for CARE, Scenario B (prediction after Consultation 6, before delivery).

Source of truth: documentation/CARE_DATASET_ANALYSIS.md, section 12.

Every one of the 162 original columns is placed in exactly one of:
  * RAW_FEATURES (71)  - passed to the model unchanged
  * EXCLUDED (91)      - never passed to the model, grouped by reason
ENGINEERED_FEATURES (6) are calculated from pre-delivery columns only.
MODEL_FEATURES = RAW_FEATURES + ENGINEERED_FEATURES (77).
"""

from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------------------
# The 162 original columns, in workbook order.
# --------------------------------------------------------------------------------------
EXPECTED_COLUMNS: tuple[str, ...] = (
    "patient_id", "preconception_consultation_recorded", "preconception_consultation_date",
    "folic_acid_dose", "folic_acid_started", "folic_acid_stopped", "HBsAg_first_trimester",
    "alcohol_use", "height_m", "anemia_first_trimester", "HIV1_HIV2_antibodies_first_trimester",
    "cervical_cytology_status", "indirect_coombs_first_trimester", "estimated_due_date",
    "last_menstrual_period", "dating_confirmed_by_first_trimester_ultrasound", "fasting_glucose",
    "blood_group", "bmi", "potassium_iodide_started", "other_psychoactive_substance_use", "PAPP_A",
    "blood_pressure_week6_diastolic", "blood_pressure_week6_systolic", "visit1_weight_kg", "RhD",
    "combined_screening_risk", "rubella_first_trimester", "nuchal_translucency_value", "tobacco_use",
    "toxoplasmosis_first_trimester", "intimate_partner_violence", "beta_hCG",
    "fetal_heartbeat_present_visit2", "ultrasound_adjusted_estimated_due_date",
    "potassium_iodide_supplementation_visit2", "blood_pressure_week16_diastolic",
    "blood_pressure_week16_systolic", "visit2_weight_kg", "abdominal_circumference_second_trimester",
    "AUDIT_result", "anemia_second_trimester", "fetal_heartbeat_present_visit3",
    "biparietal_diameter_second_trimester", "second_trimester_biometry",
    "femur_length_second_trimester", "Goodwin_risk_visit3", "Goodwin_score_visit3",
    "head_circumference_second_trimester", "potassium_iodide_supplementation_visit3",
    "second_trimester_anatomy_scan", "visit3_weight_kg", "rubella_second_trimester",
    "toxoplasmosis_second_trimester", "fetal_heartbeat_present_visit4",
    "indirect_coombs_second_trimester", "Goodwin_risk_visit4", "Goodwin_score_visit4",
    "potassium_iodide_supplementation_visit4", "blood_pressure_week29_diastolic",
    "blood_pressure_week29_systolic", "OGTT_fasting_glucose", "OGTT_1h_glucose", "OGTT_2h_glucose",
    "OGTT_performed", "visit4_weight_kg", "referred_to_gestational_diabetes_clinic",
    "fetal_heartbeat_present_visit5", "femur_length_third_trimester",
    "estimated_fetal_weight_third_trimester", "Goodwin_risk_visit5", "Goodwin_score_visit5",
    "potassium_iodide_supplementation_visit5", "abdominal_circumference_third_trimester",
    "head_circumference_third_trimester", "visit5_weight_kg", "HBsAg_third_trimester",
    "anemia_third_trimester", "HIV1_HIV2_antibodies_third_trimester", "fetal_heartbeat_present_visit6",
    "GBS_result", "Goodwin_risk_visit6", "Goodwin_score_visit6",
    "potassium_iodide_supplementation_visit6", "visit6_weight_kg", "toxoplasmosis_third_trimester",
    "intrapartum_antibiotic_prophylaxis", "fetal_presentation", "fetal_heartbeat_present_visit7",
    "Bishop_score", "referral_hospital_consultation", "instructed_on_fetal_movement_counting",
    "potassium_iodide_supplementation_visit7", "visit7_weight_kg", "breastfeeding_postpartum",
    "uterine_fundal_height_postpartum", "postpartum_anemia", "scar_healing_normal", "EPDS_ge_12",
    "EPDS_score", "Goodwin_risk_visit8", "Goodwin_score_visit8",
    "potassium_iodide_supplementation_visit8", "lochia_normal", "contraceptive_method",
    "postpartum_blood_pressure_diastolic", "postpartum_blood_pressure_systolic", "pelvic_floor_status",
    "visit8_weight_kg", "referred_to_mental_health", "postpartum_temperature",
    "contraceptive_method_in_use", "breastfeeding_4_months",
    "potassium_iodide_supplementation_4_months", "weight_4_months_postpartum_kg",
    "breastfeeding_6_months", "potassium_iodide_supplementation_6_months",
    "weight_6_months_postpartum_kg", "hemoglobin_first_trimester", "hemoglobin_second_trimester",
    "hemoglobin_third_trimester", "postpartum_hemoglobin", "maternal_age", "delivery_type",
    "gestational_age_at_delivery_weeks", "preterm_birth", "birth_weight_g", "macrosomia",
    "preeclampsia", "fetal_growth_restriction", "total_weight_gain", "postpartum_weight_loss",
    "visit1_date", "first_trimester_ultrasound_date",
    "gestational_age_at_first_trimester_ultrasound_days", "previous_hepatitis_B_vaccination",
    "previous_child_with_NTD", "family_history_of_NTD", "pregestational_diabetes",
    "epilepsy_on_anticonvulsants", "folate_metabolism_disorder", "celiac_disease",
    "inflammatory_bowel_disease", "methotrexate_use", "trimethoprim_use",
    "high_risk_folic_acid_indication", "visit2_date", "visit3_date", "visit4_date",
    "repeated_third_trimester_blood_pressure_systolic",
    "repeated_third_trimester_blood_pressure_diastolic", "third_trimester_24h_proteinuria_mg",
    "visit5_date", "estimated_fetal_weight_third_trimester_percentile", "gestational_hypertension",
    "visit6_date", "visit7_date", "delivery_date", "labor_induction", "visit8_date",
    "date_4_months_postpartum", "date_6_months_postpartum",
)

# Feature kinds
NUMERIC = "numeric"          # continuous / count / ordinal score -> median impute (+ scale for LR)
BINARY = "binary"            # 0/1 -> most-frequent impute, never scaled
CATEGORICAL = "categorical"  # text -> "missing" category + one-hot with fixed categories


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    kind: str
    group: str        # Hemoglobin, Pre-pregnancy, First trimester, Second trimester, Third trimester, Engineered
    time_point: str   # T0 (Consultation 1), T1 (Consultation 2-3), T2 (Consultation 4-6), pre-pregnancy
    description: str


_T_PRE = "Pre-pregnancy history (recorded at Consultation 1)"
_T0 = "T0 - Consultation 1 / 1T ultrasound (<=13 wk)"
_T1 = "T1 - Consultations 2-3 (16-22 wk)"
_T2 = "T2 - Consultations 4-6 (28-36 wk)"

# --------------------------------------------------------------------------------------
# 71 approved raw features (section 12.2): 3 + 12 + 25 + 12 + 19
# --------------------------------------------------------------------------------------
RAW_FEATURE_SPECS: tuple[FeatureSpec, ...] = (
    # Hemoglobin (3)
    FeatureSpec("hemoglobin_first_trimester", NUMERIC, "Hemoglobin", _T0, "Hemoglobin, 1st trimester (g/dL)"),
    FeatureSpec("hemoglobin_second_trimester", NUMERIC, "Hemoglobin", _T1, "Hemoglobin, 2nd trimester (g/dL), Consultation 3"),
    FeatureSpec("hemoglobin_third_trimester", NUMERIC, "Hemoglobin", _T2, "Hemoglobin, 3rd trimester (g/dL), Consultation 6"),
    # Pre-pregnancy history (12)
    FeatureSpec("preconception_consultation_recorded", BINARY, "Pre-pregnancy", _T_PRE, "Pre-conception consultation recorded"),
    FeatureSpec("previous_hepatitis_B_vaccination", BINARY, "Pre-pregnancy", _T_PRE, "Prior hepatitis B vaccination"),
    FeatureSpec("previous_child_with_NTD", BINARY, "Pre-pregnancy", _T_PRE, "Previous child with neural tube defect"),
    FeatureSpec("family_history_of_NTD", BINARY, "Pre-pregnancy", _T_PRE, "Family history of neural tube defect"),
    FeatureSpec("pregestational_diabetes", BINARY, "Pre-pregnancy", _T_PRE, "Pre-gestational diabetes"),
    FeatureSpec("epilepsy_on_anticonvulsants", BINARY, "Pre-pregnancy", _T_PRE, "Epilepsy treated with anticonvulsants"),
    FeatureSpec("folate_metabolism_disorder", BINARY, "Pre-pregnancy", _T_PRE, "Folate metabolism disorder"),
    FeatureSpec("celiac_disease", BINARY, "Pre-pregnancy", _T_PRE, "Celiac disease"),
    FeatureSpec("inflammatory_bowel_disease", BINARY, "Pre-pregnancy", _T_PRE, "Inflammatory bowel disease"),
    FeatureSpec("methotrexate_use", BINARY, "Pre-pregnancy", _T_PRE, "Methotrexate use, peri-conception"),
    FeatureSpec("trimethoprim_use", BINARY, "Pre-pregnancy", _T_PRE, "Trimethoprim use, peri-conception"),
    FeatureSpec("high_risk_folic_acid_indication", BINARY, "Pre-pregnancy", _T_PRE, "High-risk criterion for 5000 ug folic acid"),
    # First trimester (25)
    FeatureSpec("maternal_age", NUMERIC, "First trimester", _T0, "Maternal age (years)"),
    FeatureSpec("bmi", NUMERIC, "First trimester", _T0, "Body-mass index at visit 1 (kg/m2)"),
    FeatureSpec("blood_group", CATEGORICAL, "First trimester", _T0, "ABO blood group"),
    FeatureSpec("RhD", BINARY, "First trimester", _T0, "RhD positive"),
    FeatureSpec("tobacco_use", BINARY, "First trimester", _T0, "Tobacco use"),
    FeatureSpec("alcohol_use", BINARY, "First trimester", _T0, "Alcohol use"),
    FeatureSpec("other_psychoactive_substance_use", BINARY, "First trimester", _T0, "Other psychoactive substance use"),
    FeatureSpec("intimate_partner_violence", BINARY, "First trimester", _T0, "Intimate partner violence screen positive"),
    FeatureSpec("folic_acid_started", BINARY, "First trimester", _T0, "Folic acid started"),
    FeatureSpec("folic_acid_stopped", BINARY, "First trimester", _T0, "Folic acid discontinued"),
    FeatureSpec("potassium_iodide_started", BINARY, "First trimester", _T0, "Potassium iodide started"),
    FeatureSpec("fasting_glucose", NUMERIC, "First trimester", _T0, "Fasting glucose (mg/dL)"),
    FeatureSpec("HBsAg_first_trimester", BINARY, "First trimester", _T0, "HBsAg positive"),
    FeatureSpec("HIV1_HIV2_antibodies_first_trimester", BINARY, "First trimester", _T0, "HIV-1/2 antibodies positive"),
    FeatureSpec("rubella_first_trimester", BINARY, "First trimester", _T0, "Rubella IgG immune"),
    FeatureSpec("toxoplasmosis_first_trimester", BINARY, "First trimester", _T0, "Toxoplasma IgG immune"),
    FeatureSpec("indirect_coombs_first_trimester", BINARY, "First trimester", _T0, "Indirect Coombs positive"),
    FeatureSpec("cervical_cytology_status", CATEGORICAL, "First trimester", _T0, "Cervical cytology status"),
    FeatureSpec("blood_pressure_week6_systolic", NUMERIC, "First trimester", _T0, "Systolic BP, Consultation 1 (mmHg)"),
    FeatureSpec("blood_pressure_week6_diastolic", NUMERIC, "First trimester", _T0, "Diastolic BP, Consultation 1 (mmHg)"),
    FeatureSpec("PAPP_A", NUMERIC, "First trimester", _T0, "PAPP-A (MoM)"),
    FeatureSpec("beta_hCG", NUMERIC, "First trimester", _T0, "Free beta-hCG (MoM)"),
    FeatureSpec("nuchal_translucency_value", NUMERIC, "First trimester", _T0, "Nuchal translucency (mm)"),
    FeatureSpec("combined_screening_risk", CATEGORICAL, "First trimester", _T0, "Combined 1T screening risk"),
    FeatureSpec("gestational_age_at_first_trimester_ultrasound_days", NUMERIC, "First trimester", _T0, "Gestational age at 1T ultrasound (days)"),
    # Second trimester (12)
    FeatureSpec("blood_pressure_week16_systolic", NUMERIC, "Second trimester", _T1, "Systolic BP, week 16 (mmHg)"),
    FeatureSpec("blood_pressure_week16_diastolic", NUMERIC, "Second trimester", _T1, "Diastolic BP, week 16 (mmHg)"),
    FeatureSpec("potassium_iodide_supplementation_visit2", BINARY, "Second trimester", _T1, "Potassium iodide adherence, visit 2"),
    FeatureSpec("potassium_iodide_supplementation_visit3", BINARY, "Second trimester", _T1, "Potassium iodide adherence, visit 3"),
    FeatureSpec("AUDIT_result", BINARY, "Second trimester", _T1, "AUDIT alcohol screen positive (6.7% missing)"),
    FeatureSpec("Goodwin_score_visit3", NUMERIC, "Second trimester", _T1, "Modified Goodwin score, visit 3"),
    FeatureSpec("abdominal_circumference_second_trimester", NUMERIC, "Second trimester", _T1, "Fetal abdominal circumference (mm)"),
    FeatureSpec("biparietal_diameter_second_trimester", NUMERIC, "Second trimester", _T1, "Fetal biparietal diameter (mm)"),
    FeatureSpec("femur_length_second_trimester", NUMERIC, "Second trimester", _T1, "Fetal femur length (mm)"),
    FeatureSpec("head_circumference_second_trimester", NUMERIC, "Second trimester", _T1, "Fetal head circumference (mm)"),
    FeatureSpec("second_trimester_biometry", NUMERIC, "Second trimester", _T1, "Second-trimester biometry value (undocumented composite)"),
    FeatureSpec("second_trimester_anatomy_scan", CATEGORICAL, "Second trimester", _T1, "Anatomy scan result"),
    # Third trimester, Consultations 4-6 (19)
    FeatureSpec("blood_pressure_week29_systolic", NUMERIC, "Third trimester", _T2, "Systolic BP, week 29 (mmHg)"),
    FeatureSpec("blood_pressure_week29_diastolic", NUMERIC, "Third trimester", _T2, "Diastolic BP, week 29 (mmHg)"),
    FeatureSpec("repeated_third_trimester_blood_pressure_systolic", NUMERIC, "Third trimester", _T2, "Repeated 3T systolic BP (mmHg)"),
    FeatureSpec("repeated_third_trimester_blood_pressure_diastolic", NUMERIC, "Third trimester", _T2, "Repeated 3T diastolic BP (mmHg)"),
    FeatureSpec("third_trimester_24h_proteinuria_mg", NUMERIC, "Third trimester", _T2, "24-h proteinuria (mg/24h)"),
    FeatureSpec("referred_to_gestational_diabetes_clinic", BINARY, "Third trimester", _T2, "Gestational diabetes (referral)"),
    FeatureSpec("indirect_coombs_second_trimester", BINARY, "Third trimester", _T2, "Indirect Coombs positive, 28-30 wk"),
    FeatureSpec("GBS_result", BINARY, "Third trimester", _T2, "Group B streptococcus positive"),
    FeatureSpec("Goodwin_score_visit4", NUMERIC, "Third trimester", _T2, "Modified Goodwin score, visit 4"),
    FeatureSpec("Goodwin_score_visit5", NUMERIC, "Third trimester", _T2, "Modified Goodwin score, visit 5"),
    FeatureSpec("Goodwin_score_visit6", NUMERIC, "Third trimester", _T2, "Modified Goodwin score, visit 6"),
    FeatureSpec("potassium_iodide_supplementation_visit4", BINARY, "Third trimester", _T2, "Potassium iodide adherence, visit 4"),
    FeatureSpec("potassium_iodide_supplementation_visit5", BINARY, "Third trimester", _T2, "Potassium iodide adherence, visit 5"),
    FeatureSpec("potassium_iodide_supplementation_visit6", BINARY, "Third trimester", _T2, "Potassium iodide adherence, visit 6"),
    FeatureSpec("estimated_fetal_weight_third_trimester", NUMERIC, "Third trimester", _T2, "Estimated fetal weight, 32 wk (g)"),
    FeatureSpec("estimated_fetal_weight_third_trimester_percentile", NUMERIC, "Third trimester", _T2, "Estimated fetal weight percentile"),
    FeatureSpec("abdominal_circumference_third_trimester", NUMERIC, "Third trimester", _T2, "Fetal abdominal circumference, 32 wk (mm)"),
    FeatureSpec("head_circumference_third_trimester", NUMERIC, "Third trimester", _T2, "Fetal head circumference, 32 wk (mm)"),
    FeatureSpec("femur_length_third_trimester", NUMERIC, "Third trimester", _T2, "Fetal femur length, 32 wk (mm)"),
)

# --------------------------------------------------------------------------------------
# 6 engineered features (section 12.3)
# --------------------------------------------------------------------------------------
ENGINEERED_FEATURE_SPECS: tuple[FeatureSpec, ...] = (
    FeatureSpec("hb_trend_t2_minus_t0", NUMERIC, "Engineered", _T2,
                "hemoglobin_third_trimester - hemoglobin_first_trimester (g/dL)"),
    FeatureSpec("hb_min_antenatal", NUMERIC, "Engineered", _T2,
                "min(hemoglobin T0, T1, T2) (g/dL)"),
    FeatureSpec("weight_gain_to_visit6", NUMERIC, "Engineered", _T2,
                "visit6_weight_kg - visit1_weight_kg (kg)"),
    FeatureSpec("preeclampsia_pre_delivery", BINARY, "Engineered", _T2,
                "Both week-29 and repeated 3T BP elevated (SBP>=140 or DBP>=90) AND proteinuria >= 300 mg/24h"),
    FeatureSpec("gestational_hypertension_pre_delivery", BINARY, "Engineered", _T2,
                "Both week-29 and repeated 3T BP elevated (SBP>=140 or DBP>=90) AND proteinuria < 300 mg/24h"),
    FeatureSpec("fetal_growth_restriction_pre_delivery", BINARY, "Engineered", _T2,
                "estimated_fetal_weight_third_trimester_percentile < 10"),
)

# Columns read only to calculate engineered features; never model inputs themselves.
ENGINEERING_SOURCE_ONLY: tuple[str, ...] = ("visit1_weight_kg", "visit6_weight_kg")

RAW_FEATURES: tuple[str, ...] = tuple(s.name for s in RAW_FEATURE_SPECS)
ENGINEERED_FEATURES: tuple[str, ...] = tuple(s.name for s in ENGINEERED_FEATURE_SPECS)
MODEL_FEATURES: tuple[str, ...] = RAW_FEATURES + ENGINEERED_FEATURES
FEATURE_SPECS: dict[str, FeatureSpec] = {s.name: s for s in RAW_FEATURE_SPECS + ENGINEERED_FEATURE_SPECS}

NUMERIC_FEATURES: tuple[str, ...] = tuple(f for f in MODEL_FEATURES if FEATURE_SPECS[f].kind == NUMERIC)
BINARY_FEATURES: tuple[str, ...] = tuple(f for f in MODEL_FEATURES if FEATURE_SPECS[f].kind == BINARY)
CATEGORICAL_FEATURES: tuple[str, ...] = tuple(f for f in MODEL_FEATURES if FEATURE_SPECS[f].kind == CATEGORICAL)

# Columns required from a raw record to build all 77 features.
REQUIRED_INPUT_COLUMNS: tuple[str, ...] = RAW_FEATURES + ENGINEERING_SOURCE_ONLY

# Fixed category levels (actual values in the data; the dictionary's labels differ - see report section 2.4).
CATEGORY_LEVELS: dict[str, tuple[str, ...]] = {
    "blood_group": ("A", "AB", "B", "O"),
    "cervical_cytology_status": ("abnormal", "normal", "not_performed", "pending"),
    "combined_screening_risk": ("high", "low"),
    "second_trimester_anatomy_scan": ("abnormal", "normal"),
}
MISSING_CATEGORY = "missing"

# Missing values expected in the approved source data (Phase 2). Anything else is a validation error.
EXPECTED_FEATURE_MISSING: dict[str, int] = {"AUDIT_result": 335, "cervical_cytology_status": 257}

# --------------------------------------------------------------------------------------
# 91 excluded columns, grouped by reason (section 12.4)
# --------------------------------------------------------------------------------------
EXCLUDED: dict[str, tuple[str, ...]] = {
    "target": ("postpartum_hemoglobin", "postpartum_anemia"),
    "identifier": ("patient_id",),
    "postpartum (Consultation 8)": (
        "breastfeeding_postpartum", "uterine_fundal_height_postpartum", "scar_healing_normal",
        "EPDS_ge_12", "EPDS_score", "Goodwin_risk_visit8", "Goodwin_score_visit8",
        "potassium_iodide_supplementation_visit8", "lochia_normal", "contraceptive_method",
        "postpartum_blood_pressure_diastolic", "postpartum_blood_pressure_systolic",
        "pelvic_floor_status", "visit8_weight_kg", "referred_to_mental_health",
        "postpartum_temperature", "contraceptive_method_in_use", "postpartum_weight_loss",
        "visit8_date",
    ),
    "follow-up (4 and 6 months)": (
        "breastfeeding_4_months", "potassium_iodide_supplementation_4_months",
        "weight_4_months_postpartum_kg", "breastfeeding_6_months",
        "potassium_iodide_supplementation_6_months", "weight_6_months_postpartum_kg",
        "date_4_months_postpartum", "date_6_months_postpartum",
    ),
    "delivery": (
        "delivery_type", "gestational_age_at_delivery_weeks", "preterm_birth", "birth_weight_g",
        "macrosomia", "delivery_date", "labor_induction",
    ),
    "consultation 7 (sensitivity analysis only)": (
        "fetal_presentation", "Bishop_score", "referral_hospital_consultation",
        "instructed_on_fetal_movement_counting", "potassium_iodide_supplementation_visit7",
        "visit7_weight_kg", "total_weight_gain",
    ),
    "constant": (
        "dating_confirmed_by_first_trimester_ultrasound", "fetal_heartbeat_present_visit2",
        "fetal_heartbeat_present_visit3", "fetal_heartbeat_present_visit4",
        "fetal_heartbeat_present_visit5", "fetal_heartbeat_present_visit6",
        "fetal_heartbeat_present_visit7", "rubella_second_trimester",
    ),
    "duplicate": ("HIV1_HIV2_antibodies_third_trimester", "intrapartum_antibiotic_prophylaxis"),
    "raw date": (
        "preconception_consultation_date", "estimated_due_date", "last_menstrual_period",
        "ultrasound_adjusted_estimated_due_date", "visit1_date", "first_trimester_ultrasound_date",
        "visit2_date", "visit3_date", "visit4_date", "visit5_date", "visit6_date", "visit7_date",
    ),
    "replaced by recalculated feature": (
        "preeclampsia", "gestational_hypertension", "fetal_growth_restriction",
    ),
    "redundant": (
        "anemia_first_trimester", "anemia_second_trimester", "anemia_third_trimester",
        "Goodwin_risk_visit3", "Goodwin_risk_visit4", "Goodwin_risk_visit5", "Goodwin_risk_visit6",
        "visit1_weight_kg", "visit2_weight_kg", "visit3_weight_kg", "visit4_weight_kg",
        "visit5_weight_kg", "visit6_weight_kg", "height_m", "folic_acid_dose",
        "toxoplasmosis_second_trimester", "toxoplasmosis_third_trimester", "HBsAg_third_trimester",
        "OGTT_fasting_glucose", "OGTT_1h_glucose", "OGTT_2h_glucose", "OGTT_performed",
    ),
}

EXCLUDED_COLUMNS: tuple[str, ...] = tuple(c for cols in EXCLUDED.values() for c in cols)
EXCLUSION_REASON: dict[str, str] = {c: reason for reason, cols in EXCLUDED.items() for c in cols}

# Columns that must never reach the model in any form (leakage set): everything excluded except the
# engineering-source weights, plus anything recorded at or after delivery.
LEAKAGE_COLUMNS: tuple[str, ...] = tuple(
    c for reason in ("target", "postpartum (Consultation 8)", "follow-up (4 and 6 months)",
                     "delivery", "consultation 7 (sensitivity analysis only)")
    for c in EXCLUDED[reason]
)


def check_schema_integrity() -> None:
    """Raise AssertionError if the schema itself is inconsistent."""
    assert len(EXPECTED_COLUMNS) == 162 and len(set(EXPECTED_COLUMNS)) == 162
    assert len(RAW_FEATURES) == 71 and len(set(RAW_FEATURES)) == 71
    assert len(ENGINEERED_FEATURES) == 6
    assert len(MODEL_FEATURES) == 77 and len(set(MODEL_FEATURES)) == 77
    assert len(EXCLUDED_COLUMNS) == 91 and len(set(EXCLUDED_COLUMNS)) == 91
    assert set(RAW_FEATURES).isdisjoint(EXCLUDED_COLUMNS)
    assert set(RAW_FEATURES) | set(EXCLUDED_COLUMNS) == set(EXPECTED_COLUMNS)
    assert set(ENGINEERED_FEATURES).isdisjoint(EXPECTED_COLUMNS)
    assert set(ENGINEERING_SOURCE_ONLY) <= set(EXCLUDED_COLUMNS)
    assert set(CATEGORY_LEVELS) == set(CATEGORICAL_FEATURES)
