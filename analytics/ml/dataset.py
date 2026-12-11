from __future__ import annotations

import numpy as np
import pandas as pd

from ..models import AcademicRecord, StudentAttribute
from .features import FEATURE_COLUMNS, PASSING_GRADE, derive_at_risk

SUBJECTS_BY_STRAND = {
    "STEM": [
        "General Mathematics",
        "General Biology 1",
        "General Chemistry 1",
        "General Physics 1",
        "Statistics and Probability",
        "Oral Communication",
        "Personal Development",
        "Komunikasyon at Pananaliksik",
    ],
    "ABM": [
        "General Mathematics",
        "Fundamentals of Accountancy",
        "Business Mathematics",
        "Organization and Management",
        "Statistics and Probability",
        "Oral Communication",
        "Personal Development",
        "Komunikasyon at Pananaliksik",
    ],
    "HUMSS": [
        "General Mathematics",
        "Introduction to World Religions",
        "Disciplines and Ideas in the Social Sciences",
        "Creative Writing",
        "Statistics and Probability",
        "Oral Communication",
        "Personal Development",
        "Komunikasyon at Pananaliksik",
    ],
    "GAS": [
        "General Mathematics",
        "Earth and Life Science",
        "Understanding Culture, Society and Politics",
        "Empowerment Technologies",
        "Statistics and Probability",
        "Oral Communication",
        "Personal Development",
        "Komunikasyon at Pananaliksik",
    ],
    "TVL": [
        "General Mathematics",
        "Empowerment Technologies",
        "Food and Beverage Services",
        "Computer Systems Servicing",
        "Statistics and Probability",
        "Oral Communication",
        "Personal Development",
        "Komunikasyon at Pananaliksik",
    ],
}

SECTIONS = {
    "STEM": ["Galileo", "Newton", "Einstein"],
    "ABM": ["Adam Smith", "Keynes"],
    "HUMSS": ["Rizal", "Bonifacio"],
    "GAS": ["Magellan", "Dagohoy"],
    "TVL": ["Lumbera", "Kitcharao"],
}

DEFAULT_TERM = "Q2"
DEFAULT_SCHOOL_YEAR = "2025-2026"

FIRST_NAMES = [
    "Juan", "Maria", "Ana", "Carlo", "Jose", "Rosa", "Miguel", "Elena",
    "Paolo", "Liza", "Rico", "Angel", "Kristine", "Mark", "Jenny", "Daniel",
    "Sofia", "Adrian", "Camille", "Jerome", "Kathleen", "Patrick", "Bea",
    "Gabriel", "Nikki", "Ronnel", "Shane", "Vincent", "Lourdes", "Emmanuel",
]

LAST_NAMES = [
    "Reyes", "Santos", "Garcia", "Cruz", "Mendoza", "Bautista", "Aguilar",
    "Villanueva", "Ramos", "Torres", "Flores", "Navarro", "Salazar",
    "Domingo", "Mercado", "Castillo", "Lopez", "Soriano", "Aquino",
    "Rivera", "Padilla", "Gutierrez", "Esguerra", "Tamayo", "De Leon",
]


def _clip(value, lo, hi):
    return max(lo, min(hi, value))


def generate_synthetic_students(
    count=600,
    school_year=DEFAULT_SCHOOL_YEAR,
    term=DEFAULT_TERM,
    seed=42,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    strands = list(SUBJECTS_BY_STRAND.keys())
    strand_weights = [0.22, 0.20, 0.18, 0.20, 0.20]
    rows = []

    for i in range(count):
        strand = rng.choice(strands, p=strand_weights)
        grade_level = "11" if rng.random() < 0.5 else "12"
        section = rng.choice(SECTIONS[strand])

        ability = float(rng.normal(0.0, 1.0))

        attendance_rate = _clip(float(rng.normal(95.0, 4.0)) + 4.0 * ability, 60.0, 100.0)
        absences = round((100.0 - attendance_rate) * 45.0 / 100.0)
        tardiness = max(0, round(float(rng.normal(4.0, 2.0)) + (100.0 - attendance_rate) / 10.0))
        homework_completion = _clip(float(rng.normal(88.0, 5.0)) + 6.0 * ability, 50.0, 100.0)
        participation = _clip(float(rng.normal(85.0, 6.0)) + 8.0 * ability, 40.0, 100.0)
        conduct_grade = _clip(float(rng.normal(87.0, 3.0)) + 4.0 * ability, 78.0, 97.0)

        mean_grade = _clip(float(rng.normal(87.0, 4.5)) + 7.0 * ability, 68.0, 99.0)
        subject_grades = []
        for subject in SUBJECTS_BY_STRAND[strand]:
            subject_grades.append(
                {
                    "subject": subject,
                    "grade": round(
                        _clip(float(rng.normal(mean_grade, 3.5)), 60.0, 99.0), 2
                    ),
                }
            )
        gwa = round(
            sum(g["grade"] for g in subject_grades) / len(subject_grades), 2
        )
        failed_subjects = sum(1 for g in subject_grades if g["grade"] < PASSING_GRADE)
        at_risk = derive_at_risk(gwa, failed_subjects)

        rows.append(
            {
                "student_ref": f"SYN-{i:06d}",
                "first_name": rng.choice(FIRST_NAMES),
                "last_name": rng.choice(LAST_NAMES),
                "sex": "M" if rng.random() < 0.5 else "F",
                "grade_level": grade_level,
                "strand": strand,
                "section": section,
                "school_year": school_year,
                "term": term,
                "absences": absences,
                "tardiness": tardiness,
                "attendance_rate": round(attendance_rate, 2),
                "homework_completion": round(homework_completion, 2),
                "participation": round(participation, 2),
                "conduct_grade": round(conduct_grade, 2),
                "gwa": gwa,
                "failed_subjects": failed_subjects,
                "at_risk": at_risk,
                "subject_grades": subject_grades,
                "birth_date_offset": i % 365,
            }
        )

    return pd.DataFrame(rows)


def build_dataset_from_db(
    school_year=DEFAULT_SCHOOL_YEAR,
    term=DEFAULT_TERM,
) -> pd.DataFrame:
    records = AcademicRecord.objects.filter(
        school_year=school_year,
        term=term,
    ).values("student_id", "grade")

    attributes = StudentAttribute.objects.filter(
        school_year=school_year,
        term=term,
    ).values(
        "student_id",
        "absences",
        "tardiness",
        "attendance_rate",
        "homework_completion",
        "participation",
        "conduct_grade",
    )

    attributes_df = pd.DataFrame.from_records(attributes)
    if attributes_df.empty:
        return attributes_df

    grades_df = pd.DataFrame.from_records(records)
    if not grades_df.empty:
        grades_df["grade"] = grades_df["grade"].apply(float)
        grouped = grades_df.groupby("student_id")
        grade_summary = pd.DataFrame(
            {
                "gwa": grouped["grade"].mean().round(2),
                "failed_subjects": grouped["grade"].apply(lambda s: int((s < PASSING_GRADE).sum())),
            }
        )
        attributes_df = attributes_df.merge(
            grade_summary, left_on="student_id", right_index=True, how="inner"
        )
        attributes_df["gwa"] = attributes_df["gwa"].round(2)
        attributes_df["at_risk"] = [
            derive_at_risk(gwa, failed)
            for gwa, failed in zip(
                attributes_df["gwa"], attributes_df["failed_subjects"]
            )
        ]
    else:
        attributes_df = attributes_df.iloc[0:0]

    return attributes_df


def save_csv(dataframe: pd.DataFrame, path) -> None:
    dataframe.to_csv(path, index=False)


def load_csv(path) -> pd.DataFrame:
    return pd.read_csv(path)