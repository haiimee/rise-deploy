from datetime import date, datetime, timedelta

from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from django.test import TestCase

from .forms import (
    AcademicRecordForm,
    InterventionForm,
    StudentForm,
    SystemSettingsForm,
)
from .models import (
    AcademicRecord,
    ActivityLog,
    ActivitySubmission,
    AttendanceRecord,
    CaseNote,
    ClassActivity,
    Consent,
    Escalation,
    Guardian,
    Intervention,
    Meeting,
    Message,
    Notification,
    RiskPrediction,
    Student,
    StudentAttribute,
    SystemSetting,
)
from . import services


class Phase3DataTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.student = Student.objects.create(
            lrn="136400000001",
            first_name="Juan",
            last_name="Reyes",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )

    def test_student_form_valid(self):
        form = StudentForm(
            data={
                "lrn": "136400000002",
                "first_name": "Ana",
                "last_name": "Cruz",
                "sex": "F",
                "birth_date": "2008-02-02",
                "grade_level": "11",
                "strand": "ABM",
                "section": "Keynes",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_duplicate_lrn_rejected(self):
        form = StudentForm(
            data={
                "lrn": "136400000001",
                "first_name": "Ana",
                "last_name": "Cruz",
                "sex": "F",
                "birth_date": "2008-02-02",
                "grade_level": "11",
                "strand": "ABM",
                "section": "Keynes",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            }
        )
        self.assertFalse(form.is_valid())

    def test_grade_form_valid(self):
        form = AcademicRecordForm(
            data={
                "student": self.student.pk,
                "subject": "General Mathematics",
                "school_year": "2025-2026",
                "term": "Q2",
                "grade": "81.5",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_intervention_form_valid(self):
        form = InterventionForm(
            data={
                "student": self.student.pk,
                "intervention_type": "TUTORING",
                "assigned_to": "T. Maria",
                "status": "OPEN",
                "notes": "Weekly remediation",
                "start_date": "2026-01-10",
                "end_date": "",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)


class AccessScopingTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student_user = User.objects.create_user(
            "student", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.parent_user = User.objects.create_user(
            "parent", "p@risel", "pass", role=User.Role.PARENT
        )
        self.own = Student.objects.create(
            lrn="136400000011",
            first_name="Own",
            last_name="Kid",
            sex="F",
            birth_date=date(2008, 1, 1),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
            user=self.student_user,
        )
        self.other = Student.objects.create(
            lrn="136400000012",
            first_name="Other",
            last_name="Kid",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.guardian = Guardian.objects.create(
            user=self.parent_user, relationship="MOTHER", phone="0917"
        )
        self.guardian.students.add(self.own)
        self.teacher.taught_students.add(self.own)

    def test_teacher_can_only_view_assigned_students(self):
        self.client.login(username="teacher", password="pass")
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.other.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_teacher_student_list_contains_only_assigned_students(self):
        self.client.login(username="teacher", password="pass")
        response = self.client.get(reverse("student_list"))
        self.assertContains(response, "Own Kid")
        self.assertNotContains(response, "Other Kid")

    def test_parent_can_view_own_child_only(self):
        self.client.login(username="parent", password="pass")
        response = self.client.get(reverse("student_detail", kwargs={"pk": self.own.pk}))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.other.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_student_can_view_self_only(self):
        self.client.login(username="student", password="pass")
        response = self.client.get(reverse("student_detail", kwargs={"pk": self.own.pk}))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.other.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_from_student_detail(self):
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 302)

    def test_staff_pages_blocked_for_non_staff(self):
        self.client.login(username="student", password="pass")
        for url in ("dashboard", "student_list", "intervention_list", "student_export"):
            response = self.client.get(reverse(url))
            self.assertEqual(response.status_code, 403)

    def test_parent_dashboard_renders(self):
        self.client.login(username="parent", password="pass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Own Kid")

    def test_student_dashboard_renders(self):
        self.client.login(username="student", password="pass")
        response = self.client.get(reverse("student_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Own Kid")


class FeatureViewTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.client.login(username="teacher", password="pass")
        self.student = Student.objects.create(
            lrn="136400000021",
            first_name="Ana",
            last_name="Santos",
            sex="F",
            birth_date=date(2008, 3, 3),
            grade_level="11",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(self.student)

    def test_dashboard_renders_with_totals(self):
        RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=85.0,
            probability=0.85,
            model_version="1.0.0",
        )
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk Distribution")

    def test_student_list_renders(self):
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana")

    def test_student_create_flow(self):
        response = self.client.post(
            reverse("student_create"),
            {
                "lrn": "136400000022",
                "first_name": "Berto",
                "last_name": "Lopez",
                "sex": "M",
                "birth_date": "2008-04-04",
                "grade_level": "11",
                "strand": "TVL",
                "section": "Lumbera",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Student.objects.filter(lrn="136400000022").exists())

    def test_grade_add_flow(self):
        response = self.client.post(
            reverse("grade_create"),
            {
                "student": self.student.pk,
                "subject": "Statistics and Probability",
                "school_year": "2025-2026",
                "term": "Q2",
                "grade": "88.0",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AcademicRecord.objects.filter(student=self.student).count(), 1)

    def test_attribute_add_flow(self):
        response = self.client.post(
            reverse("attribute_create"),
            {
                "student": self.student.pk,
                "school_year": "2025-2026",
                "term": "Q2",
                "absences": 2,
                "tardiness": 1,
                "attendance_rate": "95.00",
                "homework_completion": "90.00",
                "participation": "88.00",
                "conduct_grade": "90.00",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(StudentAttribute.objects.filter(student=self.student).count(), 1)

    def test_intervention_create_and_list(self):
        response = self.client.post(
            reverse("intervention_create"),
            {
                "student": self.student.pk,
                "intervention_type": "COUNSELING",
                "assigned_to": "Guidance Office",
                "status": "OPEN",
                "notes": "",
                "start_date": "2026-01-10",
                "end_date": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Intervention.objects.count(), 1)
        response = self.client.get(reverse("intervention_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana")

    def test_prediction_export_csv(self):
        response = self.client.get(reverse("prediction_export"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")

    def test_student_export_csv(self):
        response = self.client.get(reverse("student_export"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")

    def test_student_import_csv(self):
        import csv
        import io

        stream = io.StringIO()
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "lrn",
                "first_name",
                "last_name",
                "sex",
                "birth_date",
                "grade_level",
                "strand",
                "section",
                "school_year",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "lrn": "136400000099",
                "first_name": "Imported",
                "last_name": "Student",
                "sex": "M",
                "birth_date": "2008-09-09",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Newton",
                "school_year": "2025-2026",
            }
        )
        response = self.client.post(
            reverse("student_import"), {"csv_file": io.BytesIO(stream.getvalue().encode("utf-8"))}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Student.objects.filter(lrn="136400000099").exists())

class Phase4FeatureTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            "admin", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher4", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student_user = User.objects.create_user(
            "student4", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.patient = Student.objects.create(
            lrn="136400000031",
            first_name="Mina",
            last_name="Diaz",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        AcademicRecord.objects.create(
            student=self.patient,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q1",
            grade=88.0,
        )
        AcademicRecord.objects.create(
            student=self.patient,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q2",
            grade=82.0,
        )
        RiskPrediction.objects.create(
            student=self.patient,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=80.0,
            probability=0.8,
            model_version="1.0.0",
        )
        self.teacher.taught_students.add(self.patient)

    def test_insights_renders_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("insights"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Weakest Subjects")

    def test_school_report_renders(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("school_report"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Summary by Strand")

    def test_student_report_renders_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_report", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student Report")

    def test_student_report_context_is_populated(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_report", args=[self.patient.pk]))
        context = response.context
        self.assertIn("grades_by_subject", context)
        self.assertEqual(context["grades_by_subject"]["General Mathematics"]["Q1"], 88.0)
        self.assertIsNotNone(context["latest_prediction"])
        self.assertIn("recommendations", context)

    def test_how_it_works_is_public(self):
        response = self.client.get(reverse("how_it_works"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "How RISE Works")

    def test_how_it_works_open_to_logged_in_users(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("how_it_works")).status_code, 200)
        self.client.login(username="student4", password="pass")
        self.assertEqual(self.client.get(reverse("how_it_works")).status_code, 200)

    def test_anon_cannot_see_insights(self):
        response = self.client.get(reverse("insights"))
        self.assertIn(response.status_code, (302, 403))

    def test_student_cannot_see_insights(self):
        self.client.login(username="student4", password="pass")
        self.assertEqual(self.client.get(reverse("insights")).status_code, 403)

    def test_user_management_admin_only(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 403)
        self.client.login(username="admin", password="pass")
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 200)
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "newguid",
                "first_name": "Gina",
                "last_name": "Ramos",
                "role": User.Role.GUIDANCE,
                "is_active": "on",
                "password": "Guidance#123",
                "confirm_password": "Guidance#123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newguid").exists())
        created = User.objects.get(username="newguid")
        self.assertTrue(created.check_password("Guidance#123"))

    def test_activity_log_admin_only(self):
        self.client.login(username="teacher4", password="pass")
        self.assertEqual(self.client.get(reverse("activity_log")).status_code, 403)
        self.client.login(username="admin", password="pass")
        self.assertEqual(self.client.get(reverse("activity_log")).status_code, 200)

    def test_retrain_page_loads_for_staff(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("retrain"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Retrain")

    def test_retrain_rejects_missing_columns(self):
        self.client.login(username="teacher4", password="pass")
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file = SimpleUploadedFile("bad.csv", b"foo,bar\n1,2\n", content_type="text/csv")
        response = self.client.post(reverse("retrain"), {"csv_file": csv_file})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "missing required columns")

    def test_grade_trend_context_built(self):
        self.client.login(username="teacher4", password="pass")
        response = self.client.get(reverse("student_detail", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Grade Trend by Term")

    def test_activity_logged_on_student_create(self):
        self.client.login(username="admin", password="pass")
        self.client.post(
            reverse("student_create"),
            {
                "lrn": "136400000032",
                "first_name": "Noli",
                "last_name": "Me",
                "sex": "M",
                "birth_date": "2008-05-05",
                "grade_level": "12",
                "strand": "GAS",
                "section": "Magellan",
                "school_year": "2025-2026",
                "enrollment_status": "ENROLLED",
            },
        )
        from .models import ActivityLog
        self.assertTrue(ActivityLog.objects.filter(action="student.created").exists())


class Phase5SuggestionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            "admin5", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher5", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.student = Student.objects.create(
            lrn="136400000041",
            first_name="Risa",
            last_name="Seed",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.low_student = Student.objects.create(
            lrn="136400000042",
            first_name="Kyle",
            last_name="Low",
            sex="M",
            birth_date=date(2008, 3, 3),
            grade_level="11",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=88.0,
            probability=0.88,
            model_version="1.0.0",
        )
        RiskPrediction.objects.create(
            student=self.low_student,
            school_year="2025-2026",
            term="Q2",
            risk_level="LOW",
            risk_score=12.0,
            probability=0.12,
            model_version="1.0.0",
        )
        self.teacher.taught_students.add(self.student, self.low_student)

    def test_dashboard_renders_strand_overview_and_activity(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk by Strand")
        self.assertContains(response, "STEM")
        self.assertContains(response, "Recent Activity")

    def test_student_list_sorts_by_risk(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_list") + "?sort=risk&order=desc")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.index("Risa"), content.index("Kyle"))

    def test_student_list_sorts_by_lrn(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_list") + "?sort=lrn&order=asc")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.index("136400000041"), content.index("136400000042"))

    def test_recommendation_roster_high_only(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("recommendation_roster"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risa")
        self.assertNotContains(response, "Kyle")
        self.assertContains(response, "STEM")

    def test_intervention_effectiveness_is_at_top_of_interventions(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("intervention_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Intervention Effectiveness")
        self.assertContains(response, "Interventions tracked")
        content = response.content.decode()
        self.assertLess(
            content.index("Intervention Effectiveness"),
            content.index("No interventions recorded."),
        )

    def test_insights_no_longer_shows_effectiveness_section(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("insights"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Intervention Effectiveness")

    def test_student_report_has_risk_trend(self):
        self.client.login(username="teacher5", password="pass")
        response = self.client.get(reverse("student_report", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Risk Score Trend")

    def test_retrain_page_shows_current_importance(self):
        import shutil

        from django.conf import settings
        from analytics.ml import train as train_mod

        model_dir = train_mod.model_dir()
        if (model_dir / "model.joblib").exists():
            self.client.login(username="teacher5", password="pass")
            response = self.client.get(reverse("retrain"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Feature Importance")

    def test_retrain_metrics_include_importance(self):
        import numpy as np

        from analytics.ml.features import FEATURE_COLUMNS
        from analytics.ml.train import train_model

        model, metrics = train_model(
            np.ones((20, 8)),
            np.array([0, 1] * 10),
        )
        self.assertIn("feature_importances", metrics)
        self.assertEqual(len(metrics["feature_importances"]), len(FEATURE_COLUMNS))

    def test_student_import_reports_duplicates(self):
        import csv
        import io

        self.client.login(username="teacher5", password="pass")
        stream = io.StringIO()
        writer = csv.DictWriter(
            stream,
            fieldnames=["lrn", "first_name", "last_name"],
        )
        writer.writeheader()
        writer.writerow({"lrn": "136400000041", "first_name": "Dup", "last_name": "One"})
        writer.writerow({"lrn": "", "first_name": "No", "last_name": "Lrn"})
        writer.writerow({"lrn": "136400000099", "first_name": "New", "last_name": "Two"})
        response = self.client.post(
            reverse("student_import"),
            {"csv_file": io.BytesIO(stream.getvalue().encode("utf-8"))},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Student.objects.filter(lrn="136400000099").exists())
        self.assertContains(response, "duplicate LRN")
        self.assertNotContains(response, "skipped (missing/duplicate LRN)")


class Phase6FeatureTests(TestCase):
    """Notifications, risk factors, case notes, meetings, escalations, settings, consent, messages."""

    def setUp(self):
        self.admin = User.objects.create_user(
            "admin6", "a@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "teacher6", "t@risel", "pass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "guidance6", "g@risel", "pass", role=User.Role.GUIDANCE
        )
        self.parent_user = User.objects.create_user(
            "parent6", "p@risel", "pass", role=User.Role.PARENT
        )
        self.student_user = User.objects.create_user(
            "student6", "s@risel", "pass", role=User.Role.STUDENT
        )
        self.student = Student.objects.create(
            lrn="136400000051",
            first_name="Nora",
            last_name="Faith",
            sex="F",
            birth_date=date(2008, 1, 1),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
            user=self.student_user,
        )
        self.tag = StudentAttribute.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            absences=9,
            tardiness=5,
            attendance_rate="78.00",
            homework_completion="60.00",
            participation="65.00",
            conduct_grade="72.00",
        )
        self.guardian = Guardian.objects.create(
            user=self.parent_user, relationship="MOTHER", phone="0917"
        )
        self.guardian.students.add(self.student)
        self.prediction = RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=85.0,
            probability=0.85,
            model_version="1.0.0",
        )
        self.teacher.taught_students.add(self.student)

    # ---------- Notifications ----------

    def test_notification_list_requires_login(self):
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 302)

    def test_notification_list_marks_and_reads(self):
        from .services import notify_user

        notify_user(self.teacher, "RISK", "Alert for Student 1")
        notify_user(self.teacher, "RISK", "Alert for Student 2")
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student 1")

        response = self.client.get(reverse("notification_read_all"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Notification.objects.filter(user=self.teacher, is_read=False).count(), 0)

    def test_notification_mark_read_redirects_to_link(self):
        from .services import notify_user

        notification = notify_user(
            self.teacher,
            "MEETING",
            "Meeting scheduled",
            link="/students/5/",
        )
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("notification_read", args=[notification.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].endswith("/students/5/"))
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_notifications_scoped_to_user(self):
        from .services import notify_user

        notify_user(self.guidance, "SYSTEM", "Guidance only")
        self.client.login(username="teacher6", password="pass")
        content = self.client.get(reverse("notifications")).content.decode()
        self.assertNotIn("Guidance only", content)

    # ---------- Risk factors ----------

    def test_student_risk_factors_returns_ranked_factors(self):
        factors = services.student_risk_factors(self.student, self.tag)
        self.assertEqual(len(factors), 4)
        contributions = [f["contribution"] for f in factors]
        self.assertEqual(contributions, sorted(contributions, reverse=True))
        labels = {f["label"] for f in factors}
        self.assertIn("Attendance rate", labels)
        # Low attendance should contribute strongly for this student.
        attendance = next(f for f in factors if f["feature"] == "attendance_rate")
        self.assertGreater(attendance["contribution"], 0)

    # ---------- Case notes ----------

    def test_casenote_create_sets_author_and_notifies_parent(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.post(
            reverse("casenote_create", args=[self.student.pk]),
            {"student": self.student.pk, "category": "COUNSELING", "note": "Met with student."},
        )
        self.assertEqual(response.status_code, 302)
        note = CaseNote.objects.get()
        self.assertEqual(note.author, self.teacher)
        self.assertTrue(
            Notification.objects.filter(user=self.parent_user, kind="CONSENT").exists()
        )

    def test_casenote_blocked_for_parents(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("casenote_create", args=[self.student.pk]))
        self.assertIn(response.status_code, (302, 403))

    # ---------- Meetings ----------

    def test_meeting_create_and_list(self):
        self.client.login(username="guidance6", password="pass")
        response = self.client.post(
            reverse("meeting_create"),
            {
                "student": self.student.pk,
                "advisor": self.guidance.pk,
                "scheduled_at": "2026-02-01T10:30",
                "purpose": "Review support plan",
                "status": "SCHEDULED",
                "notes": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting = Meeting.objects.get()
        self.assertEqual(meeting.created_by, self.guidance)
        self.assertTrue(
            Notification.objects.filter(user=self.parent_user, kind="MEETING").exists()
        )
        response = self.client.get(reverse("meeting_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review support plan")

    def test_meeting_update_status(self):
        meeting = Meeting.objects.create(
            student=self.student,
            advisor=self.guidance,
            scheduled_at="2026-02-01T10:30:00Z",
            purpose="Check-in",
            status="SCHEDULED",
            created_by=self.guidance,
        )
        self.client.login(username="guidance6", password="pass")
        response = self.client.post(
            reverse("meeting_update", args=[meeting.pk]),
            {
                "student": self.student.pk,
                "advisor": self.guidance.pk,
                "scheduled_at": "2026-02-01T10:30",
                "purpose": "Check-in",
                "status": "COMPLETED",
                "notes": "Went well.",
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, "COMPLETED")

    # ---------- Escalations ----------

    def test_escalation_create_and_review(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.post(
            reverse("escalation_create"),
            {
                "student": self.student.pk,
                "reason": "Repeated absence despite support.",
                "status": "OPEN",
                "resolution_notes": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        escalation = Escalation.objects.get()
        self.assertEqual(escalation.raised_by, self.teacher)

        self.client.login(username="admin6", password="pass")
        response = self.client.post(
            reverse("escalation_update", args=[escalation.pk]),
            {
                "student": self.student.pk,
                "reason": escalation.reason,
                "status": "RESOLVED",
                "resolution_notes": "Guidance contacted family.",
            },
        )
        self.assertEqual(response.status_code, 302)
        escalation.refresh_from_db()
        self.assertEqual(escalation.status, "RESOLVED")
        self.assertEqual(escalation.handled_by, self.admin)
        self.assertIsNotNone(escalation.resolved_at)

    def test_escalation_list_filter(self):
        Escalation.objects.create(
            student=self.student,
            raised_by=self.teacher,
            reason="First case",
            status="OPEN",
        )
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("escalation_list") + "?status=OPEN")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First case")

    # ---------- Settings ----------

    def test_settings_form_rejects_high_below_moderate(self):
        form = SystemSettingsForm(
            data={
                "risk_threshold_high": "0.30",
                "risk_threshold_moderate": "0.60",
                "attendance_warning": "80",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("risk_threshold_moderate", form.errors)

    def test_settings_view_updates_thresholds(self):
        self.client.login(username="admin6", password="pass")
        response = self.client.post(
            reverse("settings"),
            {
                "risk_threshold_high": "0.75",
                "risk_threshold_moderate": "0.50",
                "attendance_warning": "85",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SystemSetting.objects.get(key="risk_threshold_high").value, "0.75")

    def test_settings_view_updates_late_grace_days(self):
        self.client.login(username="admin6", password="pass")
        response = self.client.post(
            reverse("settings"),
            {
                "risk_threshold_high": "0.75",
                "risk_threshold_moderate": "0.50",
                "attendance_warning": "85",
                "late_grace_days": "5",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SystemSetting.objects.get(key="late_grace_days").value, "5")

    def test_settings_form_rejects_late_grace_above_limit(self):
        form = SystemSettingsForm(
            data={
                "risk_threshold_high": "0.70",
                "risk_threshold_moderate": "0.40",
                "attendance_warning": "80",
                "late_grace_days": "31",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("late_grace_days", form.errors)

    def test_settings_admin_only(self):
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 403)

    # ---------- Consent ----------

    def test_consent_view_parent_only(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("consent"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nora")
        self.client.login(username="teacher6", password="pass")
        self.assertEqual(self.client.get(reverse("consent")).status_code, 403)

    def test_consent_submit_grants_and_notifies_admin(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.post(
            reverse("consent"),
            {"student": self.student.pk, "is_consented": "on", "scope": "Data consent."},
        )
        self.assertEqual(response.status_code, 302)
        consent = Consent.objects.get(student=self.student)
        self.assertTrue(consent.is_consented)
        self.assertEqual(consent.giver, self.parent_user)
        self.assertTrue(
            Notification.objects.filter(
                user=self.admin, kind="CONSENT"
            ).exists()
        )

    def test_consent_pending_list_staff_only(self):
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("consent_list"))
        self.assertEqual(response.status_code, 200)
        self.client.login(username="student6", password="pass")
        self.assertIn(self.client.get(reverse("consent_list")).status_code, (302, 403))

    def test_dashboard_renders_with_pending_consent_without_giver(self):
        Consent.objects.create(student=self.student, is_consented=False, scope="Waiting")
        self.client.login(username="guidance6", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Consent pending")
        self.assertContains(response, "Nora")

    # ---------- Messages ----------

    def test_message_compose_and_detail(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.post(
            reverse("message_create"),
            {
                "recipient": self.teacher.pk,
                "student": self.student.pk,
                "subject": "About Nora",
                "body": "Please update us on her progress.",
            },
        )
        self.assertEqual(response.status_code, 302)
        message = Message.objects.get()
        self.assertEqual(message.sender, self.parent_user)
        self.assertTrue(
            Notification.objects.filter(user=self.teacher, kind="MESSAGE").exists()
        )

        # Recipient marks read on detail.
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("message_detail", args=[message.pk]))
        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        self.assertTrue(message.is_read)

    def test_message_detail_scoped_to_participants(self):
        message = Message.objects.create(
            sender=self.parent_user,
            recipient=self.guidance,
            student=self.student,
            subject="Private",
            body="Sensitive",
        )
        self.client.login(username="teacher6", password="pass")
        response = self.client.get(reverse("message_detail", args=[message.pk]))
        self.assertEqual(response.status_code, 403)

    def test_contact_staff_prefills_student(self):
        self.client.login(username="parent6", password="pass")
        response = self.client.get(reverse("contact_staff", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nora")

    def test_student_cannot_use_contact_staff_for_other(self):
        self.client.login(username="student6", password="pass")
        other = Student.objects.create(
            lrn="136400000052",
            first_name="Other",
            last_name="Kid",
            sex="M",
            birth_date=date(2008, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        response = self.client.get(reverse("contact_staff", args=[other.pk]))
        self.assertEqual(response.status_code, 403)


class TeacherScopingAndInsightsTests(TestCase):
    """Coverage for the new role scoping, interpretations, and subject insights."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher7", "t7@risel", "pass", role=User.Role.TEACHER
        )
        self.other_teacher = User.objects.create_user(
            "teacher8", "t8@risel", "pass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "guidance7", "g7@risel", "pass", role=User.Role.GUIDANCE
        )
        self.admin = User.objects.create_user(
            "admin7", "a7@risel", "pass", role=User.Role.ADMIN
        )

        self.alta = Student.objects.create(
            lrn="136400000071",
            first_name="Alta",
            last_name="Risk",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.bry = Student.objects.create(
            lrn="136400000072",
            first_name="Bry",
            last_name="Moderate",
            sex="M",
            birth_date=date(2009, 2, 2),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.cy = Student.objects.create(
            lrn="136400000073",
            first_name="Cy",
            last_name="Other",
            sex="M",
            birth_date=date(2009, 3, 3),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(self.alta, self.bry)
        self.other_teacher.taught_students.add(self.cy)

        # Mathematics has fewer low grades on average than Science, but more
        # students at risk. It must therefore be the "weakest" subject.
        for student, term, grade in [
            (self.alta, "Q1", 60.0),
            (self.alta, "Q2", 58.0),
            (self.bry, "Q2", 65.0),
            (self.cy, "Q1", 95.0),
        ]:
            AcademicRecord.objects.create(
                student=student,
                subject="Mathematics",
                school_year="2025-2026",
                term=term,
                grade=grade,
            )
        for student, term, grade in [
            (self.alta, "Q1", 30.0),
            (self.bry, "Q1", 30.0),
            (self.cy, "Q2", 20.0),
        ]:
            AcademicRecord.objects.create(
                student=student,
                subject="Science",
                school_year="2025-2026",
                term=term,
                grade=grade,
            )

        for student, term, level, score, prob in [
            (self.alta, "Q2", "HIGH", 80.0, 0.80),
            (self.bry, "Q2", "MODERATE", 50.0, 0.50),
            (self.cy, "Q2", "LOW", 12.0, 0.12),
        ]:
            RiskPrediction.objects.create(
                student=student,
                school_year="2025-2026",
                term=term,
                risk_level=level,
                risk_score=score,
                probability=prob,
                model_version="1.0.0",
            )

    def test_weakest_subject_uses_at_risk_count_not_average_grade(self):
        rows = services.weakest_subjects(scope=Student.objects.all())
        self.assertEqual(rows[0]["subject"], "Mathematics")
        self.assertEqual(rows[0]["at_risk_count"], 2)
        science = next(row for row in rows if row["subject"] == "Science")
        self.assertLess(science["avg_grade"], rows[0]["avg_grade"])
        self.assertEqual(science["at_risk_count"], 0)

    def test_adviser_and_admin_see_subject_at_risk_card(self):
        for username in ("guidance7", "admin7"):
            self.client.login(username=username, password="pass")
            response = self.client.get(reverse("insights"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Subject with most students at risk")
            self.assertContains(response, "Mathematics")
            self.assertContains(response, "Open subject overview")

    def test_teacher_student_list_has_named_risk_sort_controls(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Students")
        self.assertContains(response, "High &rarr; Low")
        self.assertContains(response, "Low &rarr; High")

    def test_teacher_sidebar_links_to_my_subjects(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("subject_list")}"')
        self.assertContains(response, "My Subjects")

    def test_my_subjects_sidebar_is_teacher_only(self):
        for username in ("guidance7", "admin7"):
            self.client.login(username=username, password="pass")
            response = self.client.get(reverse("student_list"))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, "My Subjects")
            self.assertNotContains(response, f'href="{reverse("subject_list")}"')

    def test_my_subjects_page_lists_subjects_and_filtered_links(self):
        ClassActivity.objects.create(
            title="Quiz 1: Mathematics",
            subject="Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=date(2026, 1, 15),
            max_score=100,
            created_by=self.teacher,
        )
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("subject_list"))
        self.assertEqual(response.status_code, 200)
        subjects = {
            row["subject"]: row for row in response.context["teacher_subjects"]
        }
        self.assertIn("Mathematics", subjects)
        self.assertIn("Science", subjects)
        self.assertEqual(subjects["Mathematics"]["activity_count"], 1)
        self.assertContains(
            response,
            f"{reverse('student_list')}?subject=Mathematics",
        )
        self.assertContains(
            response,
            f"{reverse('activity_list')}?subject=Mathematics",
        )
        self.assertContains(response, "inferred from your own activities")

    def test_my_subjects_page_requires_teacher_role(self):
        for username in ("guidance7", "admin7"):
            self.client.login(username=username, password="pass")
            response = self.client.get(reverse("subject_list"))
            self.assertEqual(response.status_code, 403)

    def test_teacher_dashboard_shows_my_subjects_from_grades(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        subjects = {
            row["subject"]: row for row in response.context["teacher_subjects"]
        }
        self.assertIn("Mathematics", subjects)
        self.assertIn("Science", subjects)
        self.assertTrue(subjects["Mathematics"]["has_grades"])
        self.assertContains(response, "My Subjects")
        self.assertContains(response, "grades of your assigned students")

    def test_teacher_dashboard_uses_created_activities_for_sections(self):
        ClassActivity.objects.create(
            title="Quiz 1: Mathematics",
            subject="Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=date(2026, 1, 15),
            max_score=100,
            created_by=self.teacher,
        )
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("dashboard"))
        row = next(
            row
            for row in response.context["teacher_subjects"]
            if row["subject"] == "Mathematics"
        )
        self.assertEqual(row["activity_count"], 1)
        self.assertIn("Grade 11 STEM · Galileo", row["sections"])
        self.assertContains(response, "1 activity")

    def test_student_list_filters_by_subject(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("student_list") + "?subject=Science")
        self.assertEqual(response.status_code, 200)
        names = {
            row["student"].last_name for row in response.context["student_rows"]
        }
        self.assertEqual(names, {"Risk", "Moderate"})
        self.assertEqual(response.context["filters"]["subject"], "Science")
        self.assertContains(response, 'name="subject"')

    def test_student_list_risk_sort_high_to_low_and_low_to_high(self):
        self.client.login(username="teacher7", password="pass")
        high_first = self.client.get(
            reverse("student_list") + "?sort=risk&order=desc"
        ).content.decode()
        low_first = self.client.get(
            reverse("student_list") + "?sort=risk&order=asc"
        ).content.decode()
        self.assertLess(high_first.index("Alta"), high_first.index("Bry"))
        self.assertLess(low_first.index("Bry"), low_first.index("Alta"))

    def test_subject_overview_has_students_and_interventions(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(
            reverse("subject_overview", args=["Mathematics"])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mathematics Overview")
        self.assertContains(response, "Students to Prioritize")
        self.assertContains(response, "Recommended Intervention Plan")
        self.assertContains(response, "Reteach the lowest-scoring topics")
        self.assertContains(response, "Alta")
        self.assertContains(response, "Bry")
        self.assertNotContains(response, "Cy")

    def test_subject_overview_scopes_students_by_teacher(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("subject_overview", args=["Science"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alta")
        self.assertNotContains(response, "Cy")

    def test_subject_overview_unknown_subject_returns_404(self):
        self.client.login(username="teacher7", password="pass")
        response = self.client.get(reverse("subject_overview", args=["No Such Subject"]))
        self.assertEqual(response.status_code, 404)

    def test_risk_interpretation_uses_counts_and_gives_actions(self):
        reading = services.risk_interpretation(
            {"LOW": 1, "MODERATE": 2, "HIGH": 3}
        )
        self.assertEqual(reading["tone"], "high")
        self.assertIn("3", reading["headline"])
        self.assertTrue(any("HIGH-risk" in action for action in reading["actions"]))
        self.assertTrue(any("MODERATE-risk" in action for action in reading["actions"]))


class ReportFiltersAndUiTests(TestCase):
    """Coverage for report filtering/pagination and the revised filter UI."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher9", "t9@risel", "pass", role=User.Role.TEACHER
        )
        levels = ["HIGH", "MODERATE", "LOW"] * 10
        scores = {"HIGH": 90.0, "MODERATE": 55.0, "LOW": 10.0}
        probabilities = {"HIGH": 0.9, "MODERATE": 0.55, "LOW": 0.1}
        for i, level in enumerate(levels):
            student = Student.objects.create(
                lrn=f"13640000{i:04d}",
                first_name=f"Student{i:02d}",
                last_name="Test",
                sex="M",
                birth_date=date(2009, 1, 1),
                grade_level="11",
                strand="STEM",
                section="Galileo",
                school_year="2025-2026",
            )
            self.teacher.taught_students.add(student)
            RiskPrediction.objects.create(
                student=student,
                school_year="2025-2026",
                term="Q2",
                risk_level=level,
                risk_score=scores[level],
                probability=probabilities[level],
                model_version="1.0.0",
            )

    def test_school_report_detail_table_is_paginated(self):
        self.client.login(username="teacher9", password="pass")
        response = self.client.get(reverse("school_report"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 10)
        self.assertTrue(response.context["is_paginated"])
        self.assertContains(response, "page=2")
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 3)

    def test_school_report_filter_keeps_summary_intact(self):
        self.client.login(username="teacher9", password="pass")
        response = self.client.get(reverse("school_report") + "?risk=HIGH")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 10)
        self.assertTrue(all(r.risk_level == "HIGH" for r in response.context["rows"]))
        self.assertEqual(
            sum(bucket["total"] for bucket in response.context["summary"].values()), 30
        )
        self.assertContains(response, "All risk levels")

    def test_my_students_filter_panel_has_labels_and_sort(self):
        self.client.login(username="teacher9", password="pass")
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        for text in ("Search student", "Grade level", "Strand", "Sort by risk", "Apply"):
            self.assertContains(response, text)

    def test_insights_at_risk_rate_includes_high_and_moderate(self):
        self.client.login(username="teacher9", password="pass")
        response = self.client.get(reverse("insights"))
        self.assertEqual(response.status_code, 200)
        row = response.context["sections"][0]
        self.assertEqual(row["high"], 10)
        self.assertEqual(row["moderate"], 10)
        self.assertEqual(row["at_risk_rate"], 66.7)
        self.assertContains(response, "66.7%")

    def test_intervention_effectiveness_filters_by_status(self):
        student = self.teacher.taught_students.first()
        before = RiskPrediction.objects.create(
            student=student,
            school_year="2025-2026",
            term="Q1",
            risk_level="HIGH",
            risk_score=80.0,
            probability=0.8,
            model_version="1.0.0",
        )
        after = RiskPrediction.objects.create(
            student=student,
            school_year="2025-2026",
            term="Q2",
            risk_level="LOW",
            risk_score=30.0,
            probability=0.3,
            model_version="1.0.0",
        )
        current_tz = timezone.get_current_timezone()
        RiskPrediction.objects.filter(pk=before.pk).update(
            predicted_at=timezone.make_aware(datetime(2025, 1, 1), current_tz)
        )
        RiskPrediction.objects.filter(pk=after.pk).update(
            predicted_at=timezone.make_aware(datetime(2025, 2, 1), current_tz)
        )
        Intervention.objects.create(
            student=student,
            intervention_type="TUTORING",
            status="OPEN",
            start_date=date(2025, 1, 10),
        )
        self.client.login(username="teacher9", password="pass")
        response = self.client.get(reverse("intervention_list") + "?status=OPEN")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["effectiveness"]), 1)
        self.assertEqual(response.context["outcomes"]["tracked"], 1)
        response = self.client.get(reverse("intervention_list") + "?status=COMPLETED")
        self.assertEqual(len(response.context["effectiveness"]), 0)
        self.assertEqual(response.context["outcomes"]["tracked"], 0)


class FilterValidationTests(TestCase):
    """Invalid filter values are rejected instead of silently filtering."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher8", "t8@risel", "pass", role=User.Role.TEACHER
        )
        student = Student.objects.create(
            lrn="136400009999",
            first_name="Ana",
            last_name="Valid",
            sex="F",
            birth_date=date(2009, 1, 1),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(student)
        RiskPrediction.objects.create(
            student=student,
            school_year="2025-2026",
            term="Q2",
            risk_level="HIGH",
            risk_score=80.0,
            probability=0.8,
            model_version="1.0.0",
        )
        self.client.login(username="teacher8", password="pass")

    def test_invalid_risk_and_strand_are_ignored(self):
        response = self.client.get(
            reverse("school_report") + "?risk=HACK&strand=NOT_A_STRAND"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["report_filters"]["risk"], "")
        self.assertEqual(response.context["report_filters"]["strand"], "")
        self.assertEqual(len(response.context["rows"]), 1)
        self.assertContains(response, "Invalid risk level value was ignored")

    def test_valid_filters_still_work(self):
        response = self.client.get(reverse("school_report") + "?risk=HIGH&strand=STEM")
        self.assertEqual(response.context["report_filters"]["risk"], "HIGH")
        self.assertEqual(response.context["report_filters"]["strand"], "STEM")
        self.assertEqual(len(response.context["rows"]), 1)

    def test_invalid_sort_and_order_fall_back_to_safe_defaults(self):
        response = self.client.get(
            reverse("student_list") + "?sort=DROP+TABLE&order=SIDEWAYS"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["sort"], "name")
        self.assertEqual(response.context["order"], "asc")

    def test_invalid_subject_filter_is_ignored(self):
        student = Student.objects.get(lrn="136400009999")
        AcademicRecord.objects.create(
            student=student,
            subject="Mathematics",
            school_year="2025-2026",
            term="Q1",
            grade=88,
        )
        response = self.client.get(
            reverse("student_list") + "?subject=Not+A+Real+Subject"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["filters"]["subject"], "")
        self.assertEqual(len(response.context["student_rows"]), 1)
        self.assertContains(response, "Invalid subject value was ignored")

    def test_invalid_status_is_ignored_on_interventions(self):
        response = self.client.get(reverse("intervention_list") + "?status=BOGUS")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_status"], "")
        self.assertContains(response, "Invalid status value was ignored")

    def test_oversized_search_is_truncated(self):
        long_term = "A" * 250
        response = self.client.get(reverse("student_list") + "?q=" + long_term)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["filters"]["q"]), 100)


class CascadingFilterTests(TestCase):
    """Dropdowns only offer values available under the other selections."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher10", "t10@risel", "pass", role=User.Role.TEACHER
        )
        cohort = [
            ("STEM", "11", "Galileo"),
            ("STEM", "12", "Newton"),
            ("GAS", "11", "Dagohoy"),
            ("ABM", "12", "Rizal"),
        ]
        for i, (strand, grade, section) in enumerate(cohort):
            student = Student.objects.create(
                lrn=f"13640010{i:04d}",
                first_name=f"Cas{i}",
                last_name="Cade",
                sex="M",
                birth_date=date(2009, 1, 1),
                grade_level=grade,
                strand=strand,
                section=section,
                school_year="2025-2026",
            )
            self.teacher.taught_students.add(student)
            RiskPrediction.objects.create(
                student=student,
                school_year="2025-2026",
                term="Q2",
                risk_level="HIGH",
                risk_score=90.0,
                probability=0.9,
                model_version="1.0.0",
            )
        self.client.login(username="teacher10", password="pass")

    @staticmethod
    def values(choices):
        return [value for value, _label in choices]

    def test_strand_selection_narrows_sections_and_grades(self):
        response = self.client.get(reverse("school_report") + "?strand=STEM")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["sections"]), ["Galileo", "Newton"])
        self.assertEqual(self.values(response.context["grade_levels"]), ["11", "12"])
        self.assertEqual(len(response.context["rows"]), 2)
        self.assertNotContains(response, ">Dagohoy</option>")
        self.assertNotContains(response, ">Rizal</option>")

    def test_section_selection_narrows_strands_and_grades(self):
        response = self.client.get(reverse("school_report") + "?section=Dagohoy")
        self.assertEqual(self.values(response.context["strands"]), ["GAS"])
        self.assertEqual(self.values(response.context["grade_levels"]), ["11"])
        self.assertEqual(len(response.context["rows"]), 1)

    def test_grade_selection_narrows_strands_and_sections(self):
        response = self.client.get(reverse("school_report") + "?grade_level=12")
        self.assertEqual(self.values(response.context["strands"]), ["ABM", "STEM"])
        self.assertEqual(list(response.context["sections"]), ["Newton", "Rizal"])
        self.assertEqual(len(response.context["rows"]), 2)

    def test_stale_dependent_value_is_cleared_without_warning(self):
        response = self.client.get(
            reverse("school_report") + "?strand=STEM&section=Dagohoy"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["report_filters"]["strand"], "STEM")
        self.assertEqual(response.context["report_filters"]["section"], "")
        self.assertEqual(len(response.context["rows"]), 2)
        self.assertNotContains(response, "Invalid section value was ignored")
        self.assertEqual(list(response.context["sections"]), ["Galileo", "Newton"])

    def test_my_students_has_section_dropdown_and_cascades(self):
        response = self.client.get(reverse("student_list") + "?strand=GAS")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="section"')
        self.assertEqual(list(response.context["sections"]), ["Dagohoy"])
        self.assertEqual(len(response.context["student_rows"]), 1)

    def test_roster_has_grade_dropdown_and_cascades(self):
        response = self.client.get(reverse("recommendation_roster") + "?section=Newton")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="grade_level"')
        self.assertEqual(self.values(response.context["strands"]), ["STEM"])
        self.assertEqual(self.values(response.context["grade_levels"]), ["12"])
        self.assertEqual(len(response.context["rows"]), 1)

    def test_dropdowns_apply_instantly_on_every_page(self):
        for url in (
            reverse("student_list"),
            reverse("school_report"),
            reverse("recommendation_roster"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "auto-filter")
                self.assertContains(response, "Dropdowns update the table instantly")

    def test_every_navigation_preserves_scroll_position(self):
        response = self.client.get(reverse("student_list"))
        html = response.content.decode()
        self.assertIn("rise-preserve-scroll", html)
        self.assertIn("rise-sidebar-scroll", html)
        self.assertIn("history.scrollRestoration = 'manual'", html)
        self.assertNotIn("rise-scroll-top", html)


class RecordsFeatureTests(TestCase):
    """Attendance, activities, and report card behavior and scoping."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            "records_teacher", "records@risel", "pass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "records_guidance", "guidance@risel", "pass", role=User.Role.GUIDANCE
        )
        self.own = Student.objects.create(
            lrn="136400020001",
            first_name="Mia",
            last_name="Reyes",
            sex="F",
            birth_date=date(2009, 2, 2),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.classmate = Student.objects.create(
            lrn="136400020002",
            first_name="Noel",
            last_name="Cruz",
            sex="M",
            birth_date=date(2009, 3, 3),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.outsider = Student.objects.create(
            lrn="136400020003",
            first_name="Liza",
            last_name="Mendoza",
            sex="F",
            birth_date=date(2008, 4, 4),
            grade_level="12",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(self.own, self.classmate)
        AcademicRecord.objects.create(
            student=self.own,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q1",
            grade=80,
        )
        AcademicRecord.objects.create(
            student=self.own,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q2",
            grade=90,
        )
        AcademicRecord.objects.create(
            student=self.own,
            subject="Oral Communication",
            school_year="2025-2026",
            term="Q1",
            grade=70,
        )
        AcademicRecord.objects.create(
            student=self.own,
            subject="Oral Communication",
            school_year="2025-2026",
            term="Q2",
            grade=80,
        )
        AttendanceRecord.objects.create(
            student=self.own,
            date=date(2026, 1, 12),
            status=AttendanceRecord.Status.PRESENT,
        )
        AttendanceRecord.objects.create(
            student=self.own,
            date=date(2026, 1, 13),
            status=AttendanceRecord.Status.ABSENT,
            remarks="Sick",
        )
        self.activity = ClassActivity.objects.create(
            title="Quiz 1: General Mathematics",
            subject="General Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=date(2026, 1, 15),
            max_score=100,
            created_by=self.teacher,
        )
        ActivitySubmission.objects.create(
            activity=self.activity,
            student=self.own,
            status=ActivitySubmission.Status.MISSING,
        )
        ActivitySubmission.objects.create(
            activity=self.activity,
            student=self.classmate,
            status=ActivitySubmission.Status.MISSING,
        )
        self.other_activity = ClassActivity.objects.create(
            title="Quiz 1: Fundamentals of Accountancy",
            subject="Fundamentals of Accountancy",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="12",
            strand="ABM",
            section="Keynes",
            due_date=date(2026, 1, 15),
            max_score=100,
        )
        self.client.login(username="records_teacher", password="pass")

    def test_attendance_register_is_scoped_to_teacher_students(self):
        response = self.client.get(reverse("attendance_list"))
        self.assertEqual(response.status_code, 200)
        students = list(response.context["students"])
        self.assertEqual({student.pk for student in students}, {self.own.pk, self.classmate.pk})
        self.assertContains(response, "Mia Reyes")
        self.assertNotContains(response, "Liza Mendoza")
        self.assertContains(response, "attendance-table")

    def test_attendance_summary_counts_every_status(self):
        AttendanceRecord.objects.create(
            student=self.classmate,
            date=date(2026, 1, 12),
            status=AttendanceRecord.Status.ABSENT,
        )
        response = self.client.get(
            reverse("attendance_list") + "?date=2026-01-12"
        )
        self.assertEqual(response.status_code, 200)
        summary = response.context["summary"]
        self.assertEqual(summary["PRESENT"], 1)
        self.assertEqual(summary["ABSENT"], 1)
        self.assertEqual(summary["UNRECORDED"], 0)
        self.assertEqual(response.context["summary_total"], 2)
        self.assertEqual(response.context["recorded_total"], 2)
        self.assertEqual(response.context["attendance_rate"], 50.0)

    def test_attendance_post_saves_only_visible_students(self):
        response = self.client.post(
            reverse("attendance_list"),
            {
                "date": "2026-01-20",
                "student_ids": [self.own.pk, self.outsider.pk],
                f"status_{self.own.pk}": "PRESENT",
                f"status_{self.outsider.pk}": "ABSENT",
                f"remarks_{self.own.pk}": "On time",
                f"remarks_{self.outsider.pk}": "Should not save",
            },
        )
        self.assertEqual(response.status_code, 302)
        record = AttendanceRecord.objects.get(student=self.own, date=date(2026, 1, 20))
        self.assertEqual(record.status, AttendanceRecord.Status.PRESENT)
        self.assertEqual(record.remarks, "On time")
        self.assertFalse(
            AttendanceRecord.objects.filter(
                student=self.outsider, date=date(2026, 1, 20)
            ).exists()
        )

    def test_attendance_invalid_date_does_not_save(self):
        response = self.client.post(
            reverse("attendance_list"),
            {
                "date": "not-a-date",
                "student_ids": [self.own.pk],
                f"status_{self.own.pk}": "PRESENT",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            AttendanceRecord.objects.filter(student=self.own, date=date(2026, 1, 20)).exists()
        )

    def test_activity_form_is_grouped_and_suggests_subjects(self):
        self.client.login(username="records_teacher", password="pass")
        response = self.client.get(reverse("activity_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Activity details")
        self.assertContains(response, "Class section")
        self.assertContains(response, 'name="class_section"')
        self.assertContains(
            response,
            "Grade level, strand, section, and school year come from this choice.",
        )
        self.assertContains(response, "Description / instructions")
        self.assertContains(response, "Total items / max score")
        self.assertContains(response, "Late grace period (days)")
        self.assertContains(response, "Scores will show as 8 / 10.")
        self.assertContains(response, 'list="subject-suggestions"')
        self.assertContains(
            response, '<option value="General Mathematics"></option>'
        )

    def test_activity_create_accepts_class_section_choice(self):
        response = self.client.get(reverse("activity_create"))
        form = response.context["form"]
        class_value = next(
            value for value, _label in form.fields["class_section"].choices if value
        )
        response = self.client.post(
            reverse("activity_create"),
            {
                "title": "Performance Task 2: Statistics",
                "subject": "Statistics and Probability",
                "kind": "PROJECT",
                "term": "Q2",
                "class_section": class_value,
                "due_date": "2026-02-02",
                "max_score": "50",
                "description": "Group project.",
            },
        )
        self.assertEqual(response.status_code, 302)
        activity = ClassActivity.objects.get(title="Performance Task 2: Statistics")
        school_year, grade_level, strand, section = class_value.split("|")
        self.assertEqual(activity.school_year, school_year)
        self.assertEqual(activity.grade_level, grade_level)
        self.assertEqual(activity.strand, strand)
        self.assertEqual(activity.section, section)
        self.assertEqual(
            activity.submissions.count(),
            2,
        )

    def test_activity_create_translates_duplicate_title_error(self):
        ClassActivity.objects.create(
            title="Duplicate Quiz",
            subject="General Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year=self.own.school_year,
            grade_level=self.own.grade_level,
            strand=self.own.strand,
            section=self.own.section,
            due_date=date(2026, 1, 15),
            max_score=10,
            created_by=self.teacher,
        )
        response = self.client.post(
            reverse("activity_create"),
            {
                "title": "Duplicate Quiz",
                "subject": "General Mathematics",
                "kind": "QUIZ",
                "term": "Q2",
                "school_year": self.own.school_year,
                "grade_level": self.own.grade_level,
                "strand": self.own.strand,
                "section": self.own.section,
                "due_date": "2026-02-03",
                "max_score": "10",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, "May existing activity ka nang may parehong title"
        )
        self.assertEqual(
            ClassActivity.objects.filter(title="Duplicate Quiz").count(), 1
        )

    def test_activity_create_adds_missing_submissions_for_visible_roster(self):
        response = self.client.post(
            reverse("activity_create"),
            {
                "title": "Performance Task 1: Statistics",
                "subject": "Statistics and Probability",
                "kind": "PROJECT",
                "term": "Q2",
                "school_year": "2025-2026",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Galileo",
                "due_date": "2026-02-01",
                "max_score": "100",
                "description": "Group project.",
            },
        )
        self.assertEqual(response.status_code, 302)
        activity = ClassActivity.objects.get(title="Performance Task 1: Statistics")
        self.assertEqual(
            set(
                activity.submissions.values_list("student_id", flat=True)
            ),
            {self.own.pk, self.classmate.pk},
        )
        self.assertTrue(
            activity.submissions.filter(status=ActivitySubmission.Status.MISSING).count()
            == 2
        )

    def test_teacher_cannot_open_another_sections_activity(self):
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.other_activity.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_activity_detail_auto_grades_on_time_and_marks_late_after_deadline(self):
        self.activity.due_date = timezone.localdate()
        self.activity.save(update_fields=["due_date"])
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"score_{self.own.pk}": "88",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.GRADED)
        self.assertEqual(own.score, 88)
        self.assertIsNotNone(own.submitted_at)

        self.activity.due_date = timezone.localdate() - timedelta(days=1)
        self.activity.save(update_fields=["due_date"])
        response = self.client.post(
            url,
            {
                "student_ids": [self.classmate.pk],
                f"score_{self.classmate.pk}": "75",
            },
        )
        self.assertEqual(response.status_code, 302)
        classmate = ActivitySubmission.objects.get(
            activity=self.activity, student=self.classmate
        )
        self.assertEqual(classmate.status, ActivitySubmission.Status.LATE)
        self.assertEqual(classmate.score, 75)

    def test_activity_detail_received_flag_is_automatic(self):
        self.activity.due_date = timezone.localdate() + timedelta(days=1)
        self.activity.save(update_fields=["due_date"])
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"received_{self.own.pk}": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.SUBMITTED)
        self.assertIsNone(own.score)
        self.assertIsNotNone(own.submitted_at)

        self.activity.due_date = timezone.localdate() - timedelta(days=1)
        self.activity.save(update_fields=["due_date"])
        response = self.client.post(
            url,
            {
                "student_ids": [self.classmate.pk],
                f"received_{self.classmate.pk}": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        classmate = ActivitySubmission.objects.get(
            activity=self.activity, student=self.classmate
        )
        self.assertEqual(classmate.status, ActivitySubmission.Status.LATE)
        self.assertIsNone(classmate.score)

    def test_activity_detail_keeps_on_time_status_when_scored_later(self):
        self.activity.due_date = timezone.localdate() - timedelta(days=1)
        self.activity.save(update_fields=["due_date"])
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(
            status=ActivitySubmission.Status.SUBMITTED,
            submitted_at=timezone.now() - timedelta(days=2),
        )
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"received_{self.own.pk}": "on",
                f"score_{self.own.pk}": "90",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.GRADED)
        self.assertEqual(own.score, 90)

    def test_activity_detail_excused_flag_wins_and_clears_score(self):
        self.activity.due_date = timezone.localdate()
        self.activity.save(update_fields=["due_date"])
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"score_{self.own.pk}": "50",
                f"excused_{self.own.pk}": "on",
                f"remarks_{self.own.pk}": "Medical leave",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.EXCUSED)
        self.assertIsNone(own.score)
        self.assertIsNone(own.submitted_at)

    def test_excused_requires_a_reason(self):
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})
        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "EXCUSED",
                f"score_{self.own.pk}": "5",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "write a reason in Remarks for Excused")
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.MISSING)
        self.assertIsNone(own.score)

    def test_activity_detail_rejects_score_above_max(self):
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})
        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"score_{self.own.pk}": "150",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.MISSING)
        self.assertIsNone(own.score)
        self.assertIsNone(own.submitted_at)

    def test_activity_detail_renders_automatic_status_controls(self):
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Status updates automatically")
        self.assertContains(response, "data-status-badge")
        self.assertContains(response, "score-total")
        self.assertContains(response, f'name="state_{self.own.pk}"')
        self.assertContains(response, 'value="DONE"')
        self.assertContains(response, 'value="MISSING"')
        self.assertNotContains(response, f'name="status_{self.own.pk}"')
        self.assertNotContains(response, f'name="excused_{self.own.pk}"')

    def test_activity_detail_done_and_missing_controls_save_state(self):
        self.activity.due_date = timezone.localdate()
        self.activity.save(update_fields=["due_date"])
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "DONE",
                f"score_{self.own.pk}": "8",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.GRADED)
        self.assertEqual(own.score, 8)

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "MISSING",
                f"score_{self.own.pk}": "8",
            },
        )
        self.assertEqual(response.status_code, 302)
        own.refresh_from_db()
        self.assertEqual(own.status, ActivitySubmission.Status.MISSING)
        self.assertIsNone(own.score)
        self.assertIsNone(own.submitted_at)

    def test_activity_detail_keeps_excused_row_unless_changed(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.EXCUSED)
        url = reverse("activity_detail", kwargs={"pk": self.activity.pk})
        response = self.client.get(url)
        self.assertContains(response, f'id="excused-{self.own.pk}"')
        self.assertContains(response, f'name="state_{self.own.pk}"')
        self.assertNotContains(response, f'name="excused_{self.own.pk}"')

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"excused_{self.own.pk}": "on",
                f"remarks_{self.own.pk}": "Family emergency",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.EXCUSED)

        response = self.client.post(
            url,
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "MISSING",
            },
        )
        self.assertEqual(response.status_code, 302)
        own.refresh_from_db()
        self.assertEqual(own.status, ActivitySubmission.Status.MISSING)

    def test_activity_detail_shows_score_out_of_teacher_total(self):
        self.activity.max_score = 10
        self.activity.save(update_fields=["max_score"])
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/ 10")

    def test_activity_list_shows_points_and_late_counts(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(
            status=ActivitySubmission.Status.LATE,
            score=80,
        )
        response = self.client.get(reverse("activity_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "100 pts")
        self.assertContains(response, "1 late")

    def test_activity_list_scopes_teacher(self):
        response = self.client.get(reverse("activity_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Quiz 1: General Mathematics")
        self.assertNotContains(response, "Fundamentals of Accountancy")

    def test_activity_list_filters_by_subject(self):
        oral = ClassActivity.objects.create(
            title="Speech 1: Oral Communication",
            subject="Oral Communication",
            kind=ClassActivity.Kind.PERFORMANCE,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=date(2026, 1, 16),
            max_score=50,
            created_by=self.teacher,
        )
        ActivitySubmission.objects.create(
            activity=oral,
            student=self.own,
            status=ActivitySubmission.Status.SUBMITTED,
        )
        response = self.client.get(
            reverse("activity_list") + "?subject=General%20Mathematics"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Quiz 1: General Mathematics")
        self.assertNotContains(response, "Speech 1: Oral Communication")
        self.assertContains(response, 'name="subject"')
        self.assertEqual(
            response.context["filters"]["subject"], "General Mathematics"
        )

    def test_student_detail_shows_subject_chips(self):
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "subject-chips-row")
        self.assertContains(
            response, '<span class="subject-chip">General Mathematics</span>', html=True
        )
        self.assertContains(
            response, '<span class="subject-chip">Oral Communication</span>', html=True
        )

    def test_activity_list_counts_students_without_submission_rows_as_missing(self):
        late_enrollee = Student.objects.create(
            lrn="136400020004",
            first_name="Rosa",
            last_name="Bautista",
            sex="F",
            birth_date=date(2009, 5, 5),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(late_enrollee)
        response = self.client.get(reverse("activity_list"))
        row = next(
            activity
            for activity in response.context["activities"]
            if activity.pk == self.activity.pk
        )
        self.assertEqual(row.roster_count, 3)
        self.assertEqual(row.completed_count, 0)
        self.assertEqual(row.missing_count, 3)
        self.assertEqual(row.completion_rate, 0)

    def test_activity_missing_filter_uses_live_roster(self):
        Student.objects.create(
            lrn="136400020005",
            first_name="Rosa",
            last_name="Bautista",
            sex="F",
            birth_date=date(2009, 5, 5),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        response = self.client.get(reverse("activity_list") + "?missing=1")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Quiz 1: General Mathematics")

    def test_activity_detail_marks_future_activity_not_yet_due(self):
        self.activity.due_date = timezone.localdate() + timedelta(days=5)
        self.activity.save(update_fields=["due_date"])
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 200)
        summary = response.context["summary"]
        self.assertEqual(summary["pending"], 2)
        self.assertEqual(summary["missing"], 0)
        self.assertEqual(summary["completed"], 0)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["rate"], 0)
        self.assertEqual(summary["rate_display"], "—")
        self.assertTrue(all(row["pending"] for row in response.context["rows"]))
        self.assertContains(response, "Not yet due")

        response = self.client.get(reverse("activity_list"))
        row = next(
            activity
            for activity in response.context["activities"]
            if activity.pk == self.activity.pk
        )
        self.assertEqual(row.pending_count, 2)
        self.assertEqual(row.missing_count, 0)

    def test_activity_detail_done_before_due_date_counts_as_submitted(self):
        self.activity.due_date = timezone.localdate() + timedelta(days=2)
        self.activity.save(update_fields=["due_date"])
        response = self.client.post(
            reverse("activity_detail", kwargs={"pk": self.activity.pk}),
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "DONE",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.SUBMITTED)
        self.assertIsNotNone(own.submitted_at)

    def test_activity_detail_excused_radio_wins_over_score(self):
        response = self.client.post(
            reverse("activity_detail", kwargs={"pk": self.activity.pk}),
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "EXCUSED",
                f"score_{self.own.pk}": "15",
                f"remarks_{self.own.pk}": "Medical leave",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.EXCUSED)
        self.assertIsNone(own.score)
        self.assertIsNone(own.submitted_at)
        self.assertEqual(own.remarks, "Medical leave")

    def test_activity_update_locks_class_and_writes_history(self):
        url = reverse("activity_update", kwargs={"pk": self.activity.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].fields["class_section"].disabled)
        self.assertContains(response, "readonly")
        self.assertContains(response, "Locked")
        self.assertContains(response, "cannot be changed after creation")

        response = self.client.post(
            url,
            {
                "title": "Quiz 1: General Mathematics (Revised)",
                "subject": "General Mathematics",
                "kind": "QUIZ",
                "term": "Q2",
                "school_year": "2025-2026",
                "grade_level": "12",
                "strand": "ABM",
                "section": "Keynes",
                "due_date": (timezone.localdate() + timedelta(days=7)).isoformat(),
                "max_score": "100",
                "description": "Updated instructions.",
                "class_section": "2025-2026|12|ABM|Keynes",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.activity.refresh_from_db()
        self.assertEqual(
            self.activity.title, "Quiz 1: General Mathematics (Revised)"
        )
        self.assertEqual(self.activity.section, "Galileo")
        log = ActivityLog.objects.get(
            action="activity.updated", activity=self.activity
        )
        self.assertEqual(log.user, self.teacher)

    def test_activity_update_rejects_max_score_below_existing_score(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.GRADED, score=90)
        response = self.client.post(
            reverse("activity_update", kwargs={"pk": self.activity.pk}),
            {
                "title": self.activity.title,
                "subject": self.activity.subject,
                "kind": self.activity.kind,
                "term": self.activity.term,
                "school_year": self.activity.school_year,
                "grade_level": self.activity.grade_level,
                "strand": self.activity.strand,
                "section": self.activity.section,
                "due_date": self.activity.due_date.isoformat(),
                "max_score": "80",
                "description": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Maximum score cannot be lower")
        self.assertContains(response, "Highest recorded score so far")
        self.assertContains(response, f'value="{self.activity.due_date.isoformat()}"')
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.max_score, 100)

    def test_activity_manage_is_creator_or_admin_only(self):
        User.objects.create_user(
            "other_teacher", "other@risel", "pass", role=User.Role.TEACHER
        )
        self.client.logout()
        self.client.login(username="other_teacher", password="pass")
        edit_url = reverse("activity_update", kwargs={"pk": self.activity.pk})
        delete_url = reverse("activity_delete", kwargs={"pk": self.activity.pk})
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.post(edit_url, {}).status_code, 403)
        self.assertEqual(self.client.get(delete_url).status_code, 403)
        self.assertEqual(self.client.post(delete_url).status_code, 403)

        User.objects.create_user(
            "records_admin", "admin@risel", "pass", role=User.Role.ADMIN
        )
        self.client.logout()
        self.client.login(username="records_admin", password="pass")
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        self.assertEqual(self.client.get(delete_url).status_code, 200)

    def test_activity_archive_hides_it_but_keeps_submissions(self):
        url = reverse("activity_delete", kwargs={"pk": self.activity.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "2 submission records")

        title = self.activity.title
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ClassActivity.objects.filter(pk=self.activity.pk).exists())
        archived = ClassActivity.all_objects.get(pk=self.activity.pk)
        self.assertTrue(archived.is_archived)
        self.assertIsNotNone(archived.archived_at)
        self.assertTrue(
            ActivitySubmission.objects.filter(activity_id=self.activity.pk).exists()
        )
        detail_url = reverse("activity_detail", kwargs={"pk": self.activity.pk})
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        log = ActivityLog.objects.get(action="activity.archived")
        self.assertEqual(log.activity, archived)
        self.assertIn(title, log.details)

    def test_activity_restore_brings_it_back(self):
        self.activity.is_archived = True
        self.activity.archived_at = timezone.now()
        self.activity.save(update_fields=["is_archived", "archived_at"])
        response = self.client.post(
            reverse("activity_restore", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 302)
        self.activity.refresh_from_db()
        self.assertFalse(self.activity.is_archived)
        self.assertIsNone(self.activity.archived_at)
        self.assertEqual(
            self.client.get(
                reverse("activity_detail", kwargs={"pk": self.activity.pk})
            ).status_code,
            200,
        )
        log = ActivityLog.objects.get(action="activity.restored")
        self.assertEqual(log.activity, self.activity)

    def test_archived_list_shows_archived_activities_and_restore_action(self):
        self.activity.is_archived = True
        self.activity.archived_at = timezone.now()
        self.activity.save(update_fields=["is_archived", "archived_at"])
        response = self.client.get(reverse("activity_archived_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.activity.title)
        self.assertContains(
            response,
            reverse("activity_restore", kwargs={"pk": self.activity.pk}),
        )

    def test_activity_restore_is_creator_or_admin_only(self):
        self.activity.is_archived = True
        self.activity.archived_at = timezone.now()
        self.activity.save(update_fields=["is_archived", "archived_at"])
        url = reverse("activity_restore", kwargs={"pk": self.activity.pk})
        User.objects.create_user(
            "restore_other", "restore@risel", "pass", role=User.Role.TEACHER
        )
        self.client.logout()
        self.client.login(username="restore_other", password="pass")
        self.assertEqual(self.client.post(url).status_code, 403)
        self.activity.refresh_from_db()
        self.assertTrue(self.activity.is_archived)

        User.objects.create_user(
            "restore_admin", "restoreadmin@risel", "pass", role=User.Role.ADMIN
        )
        self.client.logout()
        self.client.login(username="restore_admin", password="pass")
        self.assertEqual(self.client.post(url).status_code, 302)
        self.activity.refresh_from_db()
        self.assertFalse(self.activity.is_archived)

    def test_activity_grace_override_beats_school_setting(self):
        SystemSetting.objects.update_or_create(
            key="late_grace_days", defaults={"value": "0"}
        )
        self.activity.due_date = date(2026, 1, 10)
        self.activity.late_grace_days = 5
        self.activity.save(update_fields=["due_date", "late_grace_days"])
        self.assertEqual(
            services.automatic_submission_status(
                self.activity, received=True, received_on=date(2026, 1, 14)
            ),
            ActivitySubmission.Status.SUBMITTED,
        )
        self.activity.late_grace_days = 0
        self.activity.save(update_fields=["late_grace_days"])
        self.assertEqual(
            services.automatic_submission_status(
                self.activity, received=True, received_on=date(2026, 1, 14)
            ),
            ActivitySubmission.Status.LATE,
        )

    def test_activity_export_returns_csv_score_sheet(self):
        self.activity.max_score = 20
        self.activity.save(update_fields=["max_score"])
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(
            status=ActivitySubmission.Status.GRADED,
            score=18,
            remarks="Good work",
        )
        response = self.client.get(
            reverse("activity_export", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment;", response["Content-Disposition"])
        body = response.content.decode("utf-8-sig")
        self.assertIn("Student,LRN,Status,Score,Max score", body)
        self.assertIn("Mia Reyes", body)
        self.assertIn("Graded", body)
        self.assertIn("Good work", body)
        self.assertIn("Noel Cruz", body)
        self.assertIn("Missing", body)

    def test_activity_export_is_scoped_to_visible_students(self):
        User.objects.create_user(
            "export_other", "export@risel", "pass", role=User.Role.TEACHER
        )
        self.client.logout()
        self.client.login(username="export_other", password="pass")
        response = self.client.get(
            reverse("activity_export", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_activity_create_writes_history_entry(self):
        response = self.client.post(
            reverse("activity_create"),
            {
                "title": "Performance Task 2: Statistics",
                "subject": "Statistics and Probability",
                "kind": "PROJECT",
                "term": "Q2",
                "school_year": "2025-2026",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Galileo",
                "due_date": (timezone.localdate() + timedelta(days=10)).isoformat(),
                "max_score": "50",
                "description": "Pair project.",
            },
        )
        self.assertEqual(response.status_code, 302)
        activity = ClassActivity.objects.get(title="Performance Task 2: Statistics")
        log = ActivityLog.objects.get(action="activity.created", activity=activity)
        self.assertEqual(log.user, self.teacher)

    def test_submission_changes_write_history_for_activity_and_student(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.MISSING)
        response = self.client.post(
            reverse("activity_detail", kwargs={"pk": self.activity.pk}),
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "DONE",
                f"score_{self.own.pk}": "8",
            },
        )
        self.assertEqual(response.status_code, 302)
        log = ActivityLog.objects.get(action="submission.updated")
        self.assertEqual(log.activity, self.activity)
        self.assertEqual(log.student, self.own)
        self.assertIn("Mia Reyes", log.details)
        self.assertIn("Late", log.details)
        self.assertIn("8 / 100.00", log.details)

    def test_late_grace_days_shifts_deadline(self):
        SystemSetting.objects.update_or_create(
            key="late_grace_days", defaults={"value": "2"}
        )
        today = timezone.localdate()
        self.activity.due_date = today - timedelta(days=2)
        self.activity.save(update_fields=["due_date"])
        self.assertEqual(
            services.automatic_submission_status(self.activity, received=True),
            ActivitySubmission.Status.SUBMITTED,
        )
        self.activity.due_date = today - timedelta(days=3)
        self.activity.save(update_fields=["due_date"])
        self.assertEqual(
            services.automatic_submission_status(self.activity, received=True),
            ActivitySubmission.Status.LATE,
        )

    def test_activity_detail_shows_grace_period(self):
        SystemSetting.objects.update_or_create(
            key="late_grace_days", defaults={"value": "3"}
        )
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.activity.pk})
        )
        self.assertContains(response, 'data-grace-days="3"')
        self.assertContains(response, "3-day grace period")

    def test_student_detail_lists_recent_work(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.GRADED, score=95)
        response = self.client.get(
            reverse("student_detail", kwargs={"pk": self.own.pk})
        )
        self.assertContains(response, "Recent work")
        self.assertContains(response, "Quiz 1: General Mathematics")
        self.assertContains(response, "Graded")
        self.assertContains(response, "95")

    def test_activity_log_shows_activity_and_student_columns(self):
        User.objects.create_user(
            "records_admin", "admin@risel", "pass", role=User.Role.ADMIN
        )
        self.client.logout()
        self.client.login(username="records_admin", password="pass")
        self.client.post(
            reverse("activity_detail", kwargs={"pk": self.activity.pk}),
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "DONE",
                f"score_{self.own.pk}": "8",
            },
        )
        response = self.client.get(reverse("activity_log"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Quiz 1: General Mathematics")
        self.assertContains(response, "Mia Reyes")
        self.assertContains(response, "submission.updated")

    def test_activity_update_rejects_duplicate_title_in_same_class(self):
        ClassActivity.objects.create(
            title="Quiz 2: General Mathematics",
            subject="General Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=date(2026, 2, 1),
            max_score=100,
            created_by=self.teacher,
        )
        response = self.client.post(
            reverse("activity_update", kwargs={"pk": self.activity.pk}),
            {
                "title": "Quiz 2: General Mathematics",
                "subject": "General Mathematics",
                "kind": "QUIZ",
                "term": "Q2",
                "school_year": "2025-2026",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Galileo",
                "due_date": "2026-02-01",
                "max_score": "100",
                "description": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "May existing activity ka nang may parehong title")
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.title, "Quiz 1: General Mathematics")

    def test_activity_create_notifies_linked_students_and_guardians(self):
        student_user = User.objects.create_user(
            "records_student", "student@risel", "pass", role=User.Role.STUDENT
        )
        guardian_user = User.objects.create_user(
            "records_parent", "parent@risel", "pass", role=User.Role.PARENT
        )
        self.own.user = student_user
        self.own.save(update_fields=["user"])
        guardian = Guardian.objects.create(
            user=guardian_user,
            relationship=Guardian.Relationship.MOTHER,
            phone="09170000000",
        )
        guardian.students.add(self.own)

        response = self.client.post(
            reverse("activity_create"),
            {
                "title": "Notified Activity",
                "subject": "General Mathematics",
                "kind": "ASSIGNMENT",
                "term": "Q2",
                "school_year": "2025-2026",
                "grade_level": "11",
                "strand": "STEM",
                "section": "Galileo",
                "due_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
                "max_score": "20",
                "description": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        activity = ClassActivity.objects.get(title="Notified Activity")
        for user, link in (
            (student_user, reverse("student_dashboard")),
            (guardian_user, reverse("student_detail", kwargs={"pk": self.own.pk})),
        ):
            notification = Notification.objects.get(
                user=user, kind=Notification.Kind.ACTIVITY
            )
            self.assertEqual(notification.student, self.own)
            self.assertIn(activity.title, notification.title)
            self.assertEqual(notification.link, link)

    def test_late_grace_view_saves_as_submitted(self):
        SystemSetting.objects.update_or_create(
            key="late_grace_days", defaults={"value": "2"}
        )
        self.activity.due_date = timezone.localdate() - timedelta(days=1)
        self.activity.save(update_fields=["due_date"])
        response = self.client.post(
            reverse("activity_detail", kwargs={"pk": self.activity.pk}),
            {
                "student_ids": [self.own.pk],
                f"state_{self.own.pk}": "DONE",
            },
        )
        self.assertEqual(response.status_code, 302)
        own = ActivitySubmission.objects.get(activity=self.activity, student=self.own)
        self.assertEqual(own.status, ActivitySubmission.Status.SUBMITTED)

    def test_activity_list_pending_excludes_done_and_excused(self):
        self.activity.due_date = timezone.localdate() + timedelta(days=4)
        self.activity.save(update_fields=["due_date"])
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.GRADED, score=9)
        response = self.client.get(reverse("activity_list"))
        row = next(
            activity
            for activity in response.context["activities"]
            if activity.pk == self.activity.pk
        )
        self.assertEqual(row.completed_count, 1)
        self.assertEqual(row.pending_count, 1)
        self.assertEqual(row.missing_count, 0)

        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.classmate
        ).update(status=ActivitySubmission.Status.EXCUSED)
        response = self.client.get(reverse("activity_list"))
        row = next(
            activity
            for activity in response.context["activities"]
            if activity.pk == self.activity.pk
        )
        self.assertEqual(row.excused_count, 1)
        self.assertEqual(row.pending_count, 0)
        self.assertEqual(row.missing_count, 0)
        self.assertEqual(row.completion_rate, 50.0)

    def test_report_card_shows_grades_attendance_and_activities(self):
        ActivitySubmission.objects.filter(
            activity=self.activity, student=self.own
        ).update(status=ActivitySubmission.Status.GRADED, score=95)
        response = self.client.get(
            reverse("report_card", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Scholastic Record")
        self.assertContains(response, "General Mathematics")
        self.assertContains(response, "80.00")
        self.assertContains(response, "Attendance rate")
        self.assertContains(response, "Activity Summary by Subject")
        self.assertContains(response, "Passed")

    def test_report_card_blocks_students_outside_teacher_scope(self):
        response = self.client.get(
            reverse("report_card", kwargs={"pk": self.outsider.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_guidance_sees_all_attendance_and_report_cards(self):
        self.client.logout()
        self.client.login(username="records_guidance", password="pass")
        response = self.client.get(reverse("attendance_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Liza Mendoza")
        response = self.client.get(
            reverse("report_card", kwargs={"pk": self.outsider.pk})
        )
        self.assertEqual(response.status_code, 200)

    def test_parent_can_open_only_their_childs_report_card(self):
        parent = User.objects.create_user(
            "records_parent", "parent@risel", "pass", role=User.Role.PARENT
        )
        guardian = Guardian.objects.create(
            user=parent, relationship="MOTHER", phone="09170000000"
        )
        guardian.students.add(self.own)
        self.client.logout()
        self.client.login(username="records_parent", password="pass")
        response = self.client.get(
            reverse("report_card", kwargs={"pk": self.own.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Scholastic Record")
        response = self.client.get(
            reverse("report_card", kwargs={"pk": self.outsider.pk})
        )
        self.assertEqual(response.status_code, 403)

    def test_students_and_parents_cannot_open_the_attendance_register(self):
        parent = User.objects.create_user(
            "records_parent2", "parent2@risel", "pass", role=User.Role.PARENT
        )
        self.client.logout()
        self.client.login(username="records_parent2", password="pass")
        response = self.client.get(reverse("attendance_list"))
        self.assertEqual(response.status_code, 403)

class SystemFlowTests(TestCase):
    """Priority system flows: teacher Today, data health, exports, rollover."""

    def setUp(self):
        self.admin = User.objects.create_user(
            "flow_admin", "flowadmin@risel", "pass", role=User.Role.ADMIN
        )
        self.teacher = User.objects.create_user(
            "flow_teacher", "flowteacher@risel", "pass", role=User.Role.TEACHER
        )
        self.grade11 = Student.objects.create(
            lrn="136400090001",
            first_name="Ana",
            last_name="Lopez",
            sex="F",
            birth_date=date(2009, 5, 5),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.grade12 = Student.objects.create(
            lrn="136400090002",
            first_name="Ben",
            last_name="Santos",
            sex="M",
            birth_date=date(2008, 6, 6),
            grade_level="12",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        self.unassigned = Student.objects.create(
            lrn="136400090003",
            first_name="Cara",
            last_name="Diaz",
            sex="F",
            birth_date=date(2009, 7, 7),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.teacher.taught_students.add(self.grade11, self.grade12)
        self.activity = ClassActivity.objects.create(
            title="Today Quiz",
            subject="General Mathematics",
            kind=ClassActivity.Kind.QUIZ,
            term="Q2",
            school_year="2025-2026",
            grade_level="11",
            strand="STEM",
            section="Galileo",
            due_date=timezone.localdate(),
            max_score=20,
            created_by=self.teacher,
        )
        ActivitySubmission.objects.create(
            activity=self.activity,
            student=self.grade11,
            status=ActivitySubmission.Status.MISSING,
        )
        AcademicRecord.objects.create(
            student=self.grade11,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q1",
            grade=88,
        )
        AcademicRecord.objects.create(
            student=self.grade11,
            subject="General Mathematics",
            school_year="2025-2026",
            term="Q2",
            grade=92,
        )
        self.prediction = RiskPrediction.objects.create(
            student=self.grade11,
            school_year="2025-2026",
            term="Q2",
            risk_level=RiskPrediction.RiskLevel.HIGH,
            risk_score=0.91,
            probability=0.9300,
            model_version="test",
        )

    def test_teacher_dashboard_shows_today_panel(self):
        self.client.login(username="flow_teacher", password="pass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Activities due today")
        self.assertContains(response, "Today Quiz")
        self.assertContains(response, "Attendance not recorded today")

    def test_data_health_is_admin_only_and_lists_missing_links(self):
        self.client.login(username="flow_teacher", password="pass")
        self.assertEqual(self.client.get(reverse("data_health")).status_code, 403)

        self.client.logout()
        self.client.login(username="flow_admin", password="pass")
        response = self.client.get(reverse("data_health"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No teacher assigned")
        self.assertContains(response, "Cara Diaz")
        self.assertContains(response, "No risk prediction yet")

    def test_report_card_export_returns_csv(self):
        self.client.login(username="flow_teacher", password="pass")
        response = self.client.get(
            reverse("report_card_export", kwargs={"pk": self.grade11.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        body = response.content.decode("utf-8-sig")
        self.assertIn("Learning Area,Q1,Q2,Q3,Q4,Final,Remarks", body)
        self.assertIn("General Mathematics", body)
        self.assertIn("88", body)

    def test_recommendation_roster_export_returns_high_risk_csv(self):
        self.client.login(username="flow_teacher", password="pass")
        response = self.client.get(reverse("recommendation_export"))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8-sig")
        self.assertIn("Student,LRN,Grade level,Strand,Section", body)
        self.assertIn("Ana Lopez", body)
        self.assertIn("Academic tutoring", body)

    def test_rollover_is_admin_only_and_requires_confirmation(self):
        url = reverse("rollover")
        self.client.login(username="flow_teacher", password="pass")
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.logout()
        self.client.login(username="flow_admin", password="pass")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Grade 11 preview")

        response = self.client.post(
            url, {"next_year": "2026-2027", "confirm": "yes"}
        )
        self.assertEqual(response.status_code, 200)
        self.grade11.refresh_from_db()
        self.assertEqual(self.grade11.grade_level, "11")

    def test_rollover_promotes_grade_11_and_graduates_grade_12(self):
        self.client.login(username="flow_admin", password="pass")
        response = self.client.post(
            reverse("rollover"),
            {"next_year": "2026-2027", "confirm": "ROLLOVER"},
        )
        self.assertEqual(response.status_code, 302)
        self.grade11.refresh_from_db()
        self.grade12.refresh_from_db()
        self.unassigned.refresh_from_db()
        self.assertEqual(self.grade11.grade_level, "12")
        self.assertEqual(self.grade11.school_year, "2026-2027")
        self.assertEqual(
            self.grade12.enrollment_status, Student.EnrollmentStatus.GRADUATED
        )
        self.assertEqual(self.unassigned.grade_level, "12")
        self.assertEqual(self.unassigned.school_year, "2026-2027")
        self.assertEqual(
            SystemSetting.objects.get(key="school_year").value, "2026-2027"
        )
        log = ActivityLog.objects.get(action="system.rollover")
        self.assertIn("2 promoted", log.details)
        self.assertIn("1 graduated", log.details)

        self.client.logout()
        self.client.login(username="flow_teacher", password="pass")
        response = self.client.get(
            reverse("activity_detail", kwargs={"pk": self.activity.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana Lopez")
