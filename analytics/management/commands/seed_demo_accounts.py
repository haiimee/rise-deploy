from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from analytics.models import (
    CaseNote,
    Consent,
    Escalation,
    Guardian,
    Meeting,
    Message,
    Notification,
    Student,
)
from analytics.ml import dataset
from analytics.services import ensure_settings


class Command(BaseCommand):
    help = (
        "Create/refresh demo login accounts linked to students that already have "
        "grades and risk predictions, plus a small set of case notes, meetings, "
        "escalations, consents, messages, and notifications. Idempotent."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--school-year",
            default=dataset.DEFAULT_SCHOOL_YEAR,
            help="School year to look up students in.",
        )
        parser.add_argument(
            "--term",
            default=dataset.DEFAULT_TERM,
            help="Term predictions to attach demo interventions to.",
        )
        parser.add_argument(
            "--without-demo-data",
            action="store_true",
            help="Only ensure the accounts exist; skip sample meetings/escalations/etc.",
        )

    def _get_or_create_user(self, username, password, role, first_name, last_name):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "password": password,
                "role": role,
                "first_name": first_name,
                "last_name": last_name,
                "is_staff": role == User.Role.ADMIN,
            },
        )
        if created or not user.check_password(password):
            user.role = role
            user.first_name = first_name
            user.last_name = last_name
            user.is_staff = role == User.Role.ADMIN
            user.set_password(password)
            user.save()
        return user, created

    def _pick_student(self, risk_level, school_year, exclude):
        qs = (
            Student.objects.filter(
                school_year=school_year,
            )
            .exclude(pk__in=exclude)
            .filter(risk_predictions__risk_level=risk_level)
            .distinct()
            .order_by("pk")
        )
        student = qs.first()
        if student is None:
            qs = Student.objects.exclude(pk__in=exclude).order_by("pk")
            student = qs.first()
        return student

    def handle(self, *args, **options):
        school_year = options["school_year"]
        skip_data = options["without_demo_data"]

        ensure_settings()

        admin, _ = self._get_or_create_user(
            "admin", "RiseAdmin#2026", User.Role.ADMIN, "System", "Administrator"
        )
        teacher, _ = self._get_or_create_user(
            "teacher1", "teacher123", User.Role.TEACHER, "Maria", "Santos"
        )
        guidance, _ = self._get_or_create_user(
            "guidance1", "guidance123", User.Role.GUIDANCE, "Carla", "Mendoza"
        )

        assigned = set()
        high_student = self._pick_student("HIGH", school_year, assigned)
        if high_student:
            assigned.add(high_student.pk)
        moderate_student = self._pick_student("MODERATE", school_year, assigned)
        if moderate_student:
            assigned.add(moderate_student.pk)
        low_student = self._pick_student("LOW", school_year, assigned)
        if low_student:
            assigned.add(low_student.pk)

        demo_students = [s for s in (high_student, moderate_student, low_student) if s]
        if high_student:
            cohort = Student.objects.filter(
                grade_level=high_student.grade_level,
                strand=high_student.strand,
                section=high_student.section,
                school_year=high_student.school_year,
            )
            taught_ids = set(cohort.values_list("pk", flat=True))
            taught_ids.update(student.pk for student in demo_students)
            teacher.taught_students.set(Student.objects.filter(pk__in=taught_ids))
        if not demo_students:
            self.stderr.write("No students found; run seed_demo_data first.")
            return

        student_user, _ = self._get_or_create_user(
            "student1",
            "student123",
            User.Role.STUDENT,
            high_student.first_name,
            high_student.last_name,
        )
        for stale in Student.objects.filter(user=student_user).exclude(pk=high_student.pk):
            stale.user = None
            stale.save(update_fields=["user"])
        high_student.user = student_user
        high_student.save(update_fields=["user"])

        parent_user, _ = self._get_or_create_user(
            "parent1",
            "parent123",
            User.Role.PARENT,
            "Ana",
            "Reyes",
        )
        guardian, _ = Guardian.objects.get_or_create(
            user=parent_user,
            defaults={"relationship": Guardian.Relationship.MOTHER, "phone": "0917-555-0000"},
        )
        guardian.relationship = Guardian.Relationship.MOTHER
        guardian.students.set([s for s in demo_students])
        guardian.save()

        if not skip_data:
            self._ensure_demo_data(
                admin,
                teacher,
                guidance,
                parent_user,
                high_student,
                moderate_student,
                student_user,
            )

        self.stdout.write(self.style.SUCCESS("Demo accounts ready:"))
        self.stdout.write("  admin     / RiseAdmin#2026  (Administrator)")
        self.stdout.write("  teacher1  / teacher123       (Teacher)")
        self.stdout.write("  guidance1 / guidance123      (Guidance)")
        self.stdout.write("  student1  / student123       (Student)")
        self.stdout.write("  parent1   / parent123        (Parent/Guardian)")
        for student in demo_students:
            level = (
                student.risk_predictions.order_by("-predicted_at").first()
            )
            label = level.get_risk_level_display() if level else "no prediction"
            self.stdout.write(
                f"  - {student.lrn} {student.full_name} "
                f"[{label}; {student.school_year}] linked to "
                f"{'student1+parent1' if student.pk == high_student.pk else 'parent1'}"
            )

    def _ensure_demo_data(
        self, admin, teacher, guidance, parent_user, high_student, moderate_student, student_user
    ):
        now = timezone.now()

        if not CaseNote.objects.filter(student=high_student).exists():
            CaseNote.objects.create(
                student=high_student,
                author=guidance,
                category=CaseNote.Category.COUNSELING,
                note=(
                    "Initial counseling session after the Q2 risk flag. Concerned about "
                    "declining attendance and homework completion; agreed to a 2-week "
                    "follow-up and a parent conference."
                ),
            )
        if moderate_student and not CaseNote.objects.filter(student=moderate_student).exists():
            CaseNote.objects.create(
                student=moderate_student,
                author=teacher,
                category=CaseNote.Category.OBSERVATION,
                note="Teacher observation: participation is steady but absences are rising.",
            )

        if not Meeting.objects.filter(student=high_student).exists():
            Meeting.objects.create(
                student=high_student,
                advisor=guidance,
                scheduled_at=now + timedelta(days=2, hours=14),
                purpose="Review academic support plan",
                created_by=guidance,
            )

        if not Escalation.objects.filter(student=high_student).exists():
            Escalation.objects.create(
                student=high_student,
                raised_by=teacher,
                reason=(
                    "Repeated absences and incomplete homework for two consecutive weeks; "
                    "classroom support has not improved attendance."
                ),
            )

        if not Consent.objects.filter(student=high_student).exists():
            Consent.objects.create(
                student=high_student,
                giver=parent_user,
                is_consented=True,
                scope="Academic records and risk monitoring for the current school year.",
                agreed_at=now,
            )
        if moderate_student and not Consent.objects.filter(student=moderate_student).exists():
            Consent.objects.create(student=moderate_student, is_consented=False)

        if not Message.objects.filter(student=high_student, sender=parent_user).exists():
            Message.objects.create(
                sender=parent_user,
                recipient=guidance,
                student=high_student,
                subject="Concern about my child's progress",
                body="Good day. I'd like to discuss the recent risk alert and what we "
                "can do at home to support my child.",
            )
        if not Message.objects.filter(sender=guidance, recipient=parent_user).exists():
            Message.objects.create(
                sender=guidance,
                recipient=parent_user,
                student=high_student,
                subject="Re: Concern about my child's progress",
                body="Hello. A counselor meeting has been scheduled this week; you are "
                "welcome to join at the end of the session.",
            )

        if not Notification.objects.filter(user=parent_user, kind=Notification.Kind.RISK).exists():
            latest = high_student.risk_predictions.order_by("-predicted_at").first()
            link = f"/students/{high_student.pk}/"
            if latest:
                Notification.objects.create(
                    user=parent_user,
                    kind=Notification.Kind.RISK,
                    student=high_student,
                    title=f"Risk alert: {high_student.full_name}",
                    message=f"Your child was flagged {latest.get_risk_level_display()} "
                    f"(score {latest.risk_score}%).",
                    link=link,
                )
                for u in (admin, teacher, guidance, student_user):
                    Notification.objects.create(
                        user=u,
                        kind=Notification.Kind.RISK,
                        student=high_student,
                        title=f"Risk alert: {high_student.full_name}",
                        message=f"{latest.get_risk_level_display()} risk, score "
                        f"{latest.risk_score}%.",
                        link=link,
                    )

        if not Notification.objects.filter(
            user=guidance, kind=Notification.Kind.ESCALATION
        ).exists():
            Notification.objects.create(
                user=guidance,
                kind=Notification.Kind.ESCALATION,
                student=high_student,
                title=f"Escalation raised: {high_student.full_name}",
                message="A case was escalated and is waiting for review.",
                link=f"/students/{high_student.pk}/",
            )