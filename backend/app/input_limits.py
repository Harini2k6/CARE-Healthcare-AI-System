"""Plausibility limits for the numeric API inputs and a synthetic example patient.

The limits are a guard against typing and unit errors, not clinical reference ranges. Each one is deliberately wider than
every value seen in the training data (a unit test checks this), so no realistic record is
rejected. A value outside its range gets HTTP 422 and is never silently clipped.

The example patient is built from training-split medians and modes (numeric median, binary and
categorical mode). It describes no real or synthetic individual.
"""

from __future__ import annotations

from care_ml import schema

# name: (minimum, maximum, unit)
NUMERIC_LIMITS: dict[str, tuple[float, float, str]] = {
    "hemoglobin_first_trimester": (3.0, 22.0, "g/dL"),
    "hemoglobin_second_trimester": (3.0, 22.0, "g/dL"),
    "hemoglobin_third_trimester": (3.0, 22.0, "g/dL"),
    "maternal_age": (10.0, 65.0, "years"),
    "bmi": (10.0, 80.0, "kg/m2"),
    "fasting_glucose": (20.0, 600.0, "mg/dL"),
    "blood_pressure_week6_systolic": (50.0, 260.0, "mmHg"),
    "blood_pressure_week6_diastolic": (20.0, 180.0, "mmHg"),
    "PAPP_A": (0.0, 20.0, "MoM"),
    "beta_hCG": (0.0, 20.0, "MoM"),
    "nuchal_translucency_value": (0.0, 15.0, "mm"),
    "gestational_age_at_first_trimester_ultrasound_days": (49.0, 120.0, "days"),
    "blood_pressure_week16_systolic": (50.0, 260.0, "mmHg"),
    "blood_pressure_week16_diastolic": (20.0, 180.0, "mmHg"),
    "Goodwin_score_visit3": (0.0, 10.0, "score"),
    "abdominal_circumference_second_trimester": (50.0, 350.0, "mm"),
    "biparietal_diameter_second_trimester": (15.0, 110.0, "mm"),
    "femur_length_second_trimester": (10.0, 80.0, "mm"),
    "head_circumference_second_trimester": (60.0, 350.0, "mm"),
    "second_trimester_biometry": (0.0, 100.0, "percentile"),
    "blood_pressure_week29_systolic": (50.0, 260.0, "mmHg"),
    "blood_pressure_week29_diastolic": (20.0, 180.0, "mmHg"),
    "repeated_third_trimester_blood_pressure_systolic": (50.0, 260.0, "mmHg"),
    "repeated_third_trimester_blood_pressure_diastolic": (20.0, 180.0, "mmHg"),
    "third_trimester_24h_proteinuria_mg": (0.0, 20000.0, "mg/24h"),
    "Goodwin_score_visit4": (0.0, 10.0, "score"),
    "Goodwin_score_visit5": (0.0, 10.0, "score"),
    "Goodwin_score_visit6": (0.0, 10.0, "score"),
    "estimated_fetal_weight_third_trimester": (200.0, 6000.0, "g"),
    "estimated_fetal_weight_third_trimester_percentile": (0.0, 100.0, "percentile"),
    "abdominal_circumference_third_trimester": (100.0, 500.0, "mm"),
    "head_circumference_third_trimester": (150.0, 450.0, "mm"),
    "femur_length_third_trimester": (25.0, 100.0, "mm"),
    "visit1_weight_kg": (25.0, 250.0, "kg"),
    "visit6_weight_kg": (25.0, 250.0, "kg"),
}

# Inputs that must not be null. Every other input may be null: it is then imputed inside the saved
# pipeline, using the training median or mode.
NON_NULLABLE: tuple[str, ...] = (
    "hemoglobin_first_trimester",
    "hemoglobin_second_trimester",
    "hemoglobin_third_trimester",
)

EXAMPLE_PATIENT: dict[str, object] = {
    "hemoglobin_first_trimester": 12.3, "hemoglobin_second_trimester": 11.5, "hemoglobin_third_trimester": 11.5,
    "preconception_consultation_recorded": 0, "previous_hepatitis_B_vaccination": 1, "previous_child_with_NTD": 0,
    "family_history_of_NTD": 0, "pregestational_diabetes": 0, "epilepsy_on_anticonvulsants": 0,
    "folate_metabolism_disorder": 0, "celiac_disease": 0, "inflammatory_bowel_disease": 0, "methotrexate_use": 0,
    "trimethoprim_use": 0, "high_risk_folic_acid_indication": 0, "maternal_age": 29, "bmi": 24.2,
    "blood_group": "O", "RhD": 1, "tobacco_use": 0, "alcohol_use": 0, "other_psychoactive_substance_use": 0,
    "intimate_partner_violence": 0, "folic_acid_started": 1, "folic_acid_stopped": 0, "potassium_iodide_started": 1,
    "fasting_glucose": 80, "HBsAg_first_trimester": 0, "HIV1_HIV2_antibodies_first_trimester": 0,
    "rubella_first_trimester": 1, "toxoplasmosis_first_trimester": 0, "indirect_coombs_first_trimester": 0,
    "cervical_cytology_status": "normal", "blood_pressure_week6_systolic": 115.3, "blood_pressure_week6_diastolic": 70.7,
    "PAPP_A": 0.96, "beta_hCG": 0.99, "nuchal_translucency_value": 1.83, "combined_screening_risk": "low",
    "gestational_age_at_first_trimester_ultrasound_days": 84, "blood_pressure_week16_systolic": 117.5,
    "blood_pressure_week16_diastolic": 72, "potassium_iodide_supplementation_visit2": 1,
    "potassium_iodide_supplementation_visit3": 1, "AUDIT_result": 0, "Goodwin_score_visit3": 2,
    "abdominal_circumference_second_trimester": 163.55, "biparietal_diameter_second_trimester": 52.2,
    "femur_length_second_trimester": 33.9, "head_circumference_second_trimester": 185.3,
    "second_trimester_biometry": 49.9, "second_trimester_anatomy_scan": "normal",
    "blood_pressure_week29_systolic": 120.1, "blood_pressure_week29_diastolic": 74.7,
    "repeated_third_trimester_blood_pressure_systolic": 120.1,
    "repeated_third_trimester_blood_pressure_diastolic": 75, "third_trimester_24h_proteinuria_mg": 82.4,
    "referred_to_gestational_diabetes_clinic": 0, "indirect_coombs_second_trimester": 0, "GBS_result": 0,
    "Goodwin_score_visit4": 2, "Goodwin_score_visit5": 2, "Goodwin_score_visit6": 2,
    "potassium_iodide_supplementation_visit4": 1, "potassium_iodide_supplementation_visit5": 1,
    "potassium_iodide_supplementation_visit6": 1, "estimated_fetal_weight_third_trimester": 1924.2,
    "estimated_fetal_weight_third_trimester_percentile": 52, "abdominal_circumference_third_trimester": 288,
    "head_circumference_third_trimester": 302.4, "femur_length_third_trimester": 61.1,
    # Engineering-only inputs: the median weight gain in training is 9.6 kg.
    "visit1_weight_kg": 64.0, "visit6_weight_kg": 73.6,
}


def input_kind(name: str) -> str:
    """numeric | binary | categorical for each of the 73 API inputs (the two weights are numeric)."""
    if name in schema.ENGINEERING_SOURCE_ONLY:
        return schema.NUMERIC
    return schema.FEATURE_SPECS[name].kind


def input_description(name: str) -> str:
    if name in schema.ENGINEERING_SOURCE_ONLY:
        visit = "Consultation 1" if name.startswith("visit1") else "Consultation 6"
        return f"Maternal weight at {visit} (kg); used only to compute weight_gain_to_visit6"
    return schema.FEATURE_SPECS[name].description
