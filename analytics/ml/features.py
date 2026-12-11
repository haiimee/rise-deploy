PASSING_GRADE = 75.0
RISK_THRESHOLD = 80.0

FEATURE_COLUMNS = [
    "absences",
    "tardiness",
    "attendance_rate",
    "homework_completion",
    "participation",
    "conduct_grade",
    "gwa",
    "failed_subjects",
]


def derive_at_risk(gwa, failed_subjects):
    return int(gwa < RISK_THRESHOLD or failed_subjects > 0)