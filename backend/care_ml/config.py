"""Project-wide constants. Changing any of these changes the approved architecture."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

DATASET_PATH = PROJECT_ROOT / "dataset" / "Complete Pregnant patients - Synthetic Dataset.xlsx"
DATASET_SHEET = "dataset_en"
EXPECTED_N_ROWS = 5000
EXPECTED_N_COLUMNS = 162

PROCESSED_DIR = BACKEND_DIR / "data" / "processed"
TRAIN_CSV = PROCESSED_DIR / "train.csv"
TEST_CSV = PROCESSED_DIR / "test.csv"
MODELS_DIR = BACKEND_DIR / "models"
RESULTS_DIR = BACKEND_DIR / "results"

# Phase 4 operating-threshold policy: highest threshold whose out-of-fold training recall >= target.
TARGET_RECALL = 0.90
DEFAULT_THRESHOLD = 0.50
# Clinical reference rule (comparison only, not a model): third-trimester Hb < 11.0 g/dL.
REFERENCE_RULE_FEATURE = "hemoglobin_third_trimester"
REFERENCE_RULE_THRESHOLD_G_DL = 11.0
DOCUMENTATION_DIR = PROJECT_ROOT / "documentation"

# Isolated storage for uploaded-dataset runs (never the baseline folders above).
RUNS_DIR = BACKEND_DIR / "runs"
# Data-completeness limits for uploaded datasets, as a share of the 70 optional inputs that must be imputed
# (the three antenatal Hb values are always required). These are data-quality limits, not clinical thresholds.
IMPUTATION_WARN_FRACTION = 0.5
INSUFFICIENT_INFO_FRACTION = 0.8

# Target definition (approved): postpartum anemia = postpartum Hb strictly below 10.0 g/dL.
HB_THRESHOLD_G_DL = 10.0
TARGET_SOURCE_COLUMN = "postpartum_hemoglobin"
TARGET_REFERENCE_COLUMN = "postpartum_anemia"
TARGET_NAME = "postpartum_anemia_target"
ID_COLUMN = "patient_id"

# Expected class counts in the approved dataset (verified in Phase 2).
EXPECTED_POSITIVES = 989
EXPECTED_NEGATIVES = 4011

# Split and cross-validation (approved).
RANDOM_SEED = 42
TEST_SIZE = 0.25
CV_N_SPLITS = 5
CV_N_REPEATS = 5

# Pre-eclampsia / gestational-hypertension rule (as generated in the dataset; verified 0 differences).
BP_SYSTOLIC_ELEVATED = 140.0
BP_DIASTOLIC_ELEVATED = 90.0
PROTEINURIA_PREECLAMPSIA_MG = 300.0
FGR_PERCENTILE_CUTOFF = 10.0

DISCLAIMER = "Trained on synthetic data - not for clinical use."
