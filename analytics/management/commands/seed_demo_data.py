from datetime import date, timedelta

from django.core.management.base import BaseCommand

from analytics.models import AcademicRecord, Student, StudentAttribute
from analytics.ml import dataset


class Command(BaseCommand):
    help = "Seed the database with realistic synthetic SHS students, grades, and attributes for demo and model training."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=600)
        parser.add_argument("--school-year", default=dataset.DEFAULT_SCHOOL_YEAR)
        parser.add_argument("--term", default=dataset.DEFAULT_TERM)

    def handle(self, *args, **options):
        count = options["count"]
        school_year = options["school_year"]
        term = options["term"]

        existing = Student.objects.filter(lrn__startswith="1364").order_by("-lrn").first()
        next_lrn = int(existing.lrn[4:]) + 1 if existing else 100001

        rows = dataset.generate_synthetic_students(count, school_year, term)
        self.stdout.write(f"Generated {len(rows)} synthetic students.")

        students = [
            Student(
                lrn=f"1364{next_lrn + i:08d}",
                first_name=row["first_name"],
                last_name=row["last_name"],
                sex=row["sex"],
                birth_date=date(2006, 1, 1) + timedelta(days=int(row["birth_date_offset"])),
                grade_level=row["grade_level"],
                strand=row["strand"],
                section=row["section"],
                school_year=school_year,
            )
            for i, row in rows.iterrows()
        ]
        Student.objects.bulk_create(students, batch_size=500)

        student_by_lrn = {s.lrn: s for s in students}
        attributes = []
        academic_records = []
        for i, row in rows.iterrows():
            student = student_by_lrn[f"1364{next_lrn + i:08d}"]
            attributes.append(
                StudentAttribute(
                    student=student,
                    school_year=school_year,
                    term=term,
                    absences=row["absences"],
                    tardiness=row["tardiness"],
                    attendance_rate=row["attendance_rate"],
                    homework_completion=row["homework_completion"],
                    participation=row["participation"],
                    conduct_grade=row["conduct_grade"],
                )
            )
            for subject_grade in row["subject_grades"]:
                academic_records.append(
                    AcademicRecord(
                        student=student,
                        subject=subject_grade["subject"],
                        school_year=school_year,
                        term=term,
                        grade=subject_grade["grade"],
                    )
                )

        StudentAttribute.objects.bulk_create(attributes, batch_size=500)
        AcademicRecord.objects.bulk_create(academic_records, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(students)} students ({len(academic_records)} grade records, "
                f"{len(attributes)} attribute sets) for {school_year} {term}."
            )
        )