from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from analytics.ml import dataset
from analytics.models import (
    ActivitySubmission,
    AttendanceRecord,
    ClassActivity,
    Student,
)


class Command(BaseCommand):
    help = (
        "Seed idempotent demo attendance records and section activities so the "
        "Attendance, Activities, and Report Card pages have realistic data."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=10)
        parser.add_argument("--activities-per-section", type=int, default=3)
        parser.add_argument("--school-year", default=dataset.DEFAULT_SCHOOL_YEAR)
        parser.add_argument("--term", default=dataset.DEFAULT_TERM)

    def handle(self, *args, **options):
        days = max(1, options["days"])
        per_section = max(1, options["activities_per_section"])
        school_year = options["school_year"]
        term = options["term"]
        today = timezone.localdate()

        students = list(
            Student.objects.filter(school_year=school_year)
            .prefetch_related("teachers")
            .order_by("pk")
        )
        if not students:
            self.stdout.write(self.style.WARNING("No students found to seed."))
            return
        teacher_by_student = {
            student.pk: next(iter(student.teachers.all()), None)
            for student in students
        }

        weekdays = []
        cursor = today
        while len(weekdays) < days:
            if cursor.weekday() < 5:
                weekdays.append(cursor)
            cursor -= timedelta(days=1)

        attendance_rows = []
        for day_index, day in enumerate(weekdays):
            for student in students:
                pattern = (student.pk * 7 + day_index * 3) % 23
                if pattern == 0:
                    status = AttendanceRecord.Status.ABSENT
                    remarks = "No excuse letter on file"
                elif pattern in (1, 2):
                    status = AttendanceRecord.Status.LATE
                    remarks = "Arrived after the bell"
                elif pattern == 3:
                    status = AttendanceRecord.Status.EXCUSED
                    remarks = "Excused absence"
                else:
                    status = AttendanceRecord.Status.PRESENT
                    remarks = ""
                teacher = teacher_by_student.get(student.pk)
                attendance_rows.append(
                    AttendanceRecord(
                        student=student,
                        date=day,
                        status=status,
                        remarks=remarks,
                        recorded_by=teacher,
                    )
                )
        AttendanceRecord.objects.bulk_create(
            attendance_rows, ignore_conflicts=True, batch_size=1000
        )

        groups = {}
        for student in students:
            key = (
                student.grade_level,
                student.strand,
                student.section,
                student.school_year,
            )
            groups.setdefault(key, []).append(student)

        kinds = [
            ClassActivity.Kind.QUIZ,
            ClassActivity.Kind.ASSIGNMENT,
            ClassActivity.Kind.PROJECT,
            ClassActivity.Kind.PERFORMANCE,
        ]
        created_activities = 0
        created_submissions = 0
        for (grade_level, strand, section, group_year), group in groups.items():
            subjects = dataset.SUBJECTS_BY_STRAND.get(
                strand, ["General Mathematics"]
            )
            creator = next(
                (
                    teacher_by_student.get(student.pk)
                    for student in group
                    if teacher_by_student.get(student.pk)
                ),
                None,
            )
            for index in range(per_section):
                kind = kinds[index % len(kinds)]
                subject = subjects[index % len(subjects)]
                title = f"{kind.label} {index + 1}: {subject}"
                activity, created = ClassActivity.objects.get_or_create(
                    title=title,
                    subject=subject,
                    school_year=group_year,
                    term=term,
                    grade_level=grade_level,
                    strand=strand,
                    section=section,
                    defaults={
                        "kind": kind,
                        "due_date": today - timedelta(days=2 + index * 2),
                        "max_score": Decimal("100"),
                        "description": (
                            f"Class {kind.label.lower()} for {subject}. "
                            "Submit on or before the due date."
                        ),
                        "created_by": creator,
                    },
                )
                if created:
                    created_activities += 1

                submissions = []
                for student in group:
                    pattern = (student.pk + activity.pk + index) % 17
                    if pattern == 0:
                        status = ActivitySubmission.Status.MISSING
                    elif pattern == 1:
                        status = ActivitySubmission.Status.LATE
                    elif pattern == 2:
                        status = ActivitySubmission.Status.EXCUSED
                    elif pattern <= 8:
                        status = ActivitySubmission.Status.SUBMITTED
                    else:
                        status = ActivitySubmission.Status.GRADED
                    score = None
                    submitted_at = None
                    if status == ActivitySubmission.Status.GRADED:
                        score = Decimal(
                            str(75 + ((student.pk + activity.pk) % 21))
                        )
                    if status in ActivitySubmission.COMPLETED_STATUSES:
                        submitted_at = timezone.now() - timedelta(days=2)
                    submissions.append(
                        ActivitySubmission(
                            activity=activity,
                            student=student,
                            status=status,
                            score=score,
                            submitted_at=submitted_at,
                            updated_by=creator,
                        )
                    )
                before = ActivitySubmission.objects.filter(
                    activity=activity
                ).count()
                ActivitySubmission.objects.bulk_create(
                    submissions, ignore_conflicts=True, batch_size=500
                )
                after = ActivitySubmission.objects.filter(activity=activity).count()
                created_submissions += max(after - before, 0)

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded attendance for "
                f"{len(students)} students over {len(weekdays)} school day(s); "
                f"{created_activities} new activity(ies), "
                f"{created_submissions} new submission(s)."
            )
        )
