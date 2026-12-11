"""Double-confirmation regression tests for sensitive admin deletions."""

from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from analytics.models import ActivityLog, Consent, RiskPrediction, Student


class SensitiveDeleteConfirmationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            "admin_sensitive", "admin_sensitive@rise.local", "pass"
        )
        self.client.force_login(self.admin)
        self.student = Student.objects.create(
            lrn="999999999999",
            first_name="Luis",
            last_name="Cruz",
            sex=Student.Sex.MALE,
            birth_date=date(2010, 1, 10),
            grade_level=Student.GradeLevel.GRADE_12,
            strand=Student.Strand.ABM,
            section="B",
            school_year="2025-2026",
        )
        self.consent = Consent.objects.create(student=self.student, is_consented=True)
        self.prediction = RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q1",
            risk_level=RiskPrediction.RiskLevel.LOW,
            risk_score=10,
            probability=0.1,
            model_version="test",
        )
        self.log = ActivityLog.objects.create(
            user=self.admin, action="test.action", details="sensitive"
        )

    def assert_double_confirmation_required(self, model_name, obj):
        model = type(obj)
        url = reverse(f"admin:analytics_{model_name}_delete", args=[obj.pk])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Type DELETE to confirm")

        attempts = (
            {},
            {"confirm_delete": "on"},
            {"confirm_delete": "on", "confirmation": "delete"},
            {"confirmation": "DELETE"},
        )
        for data in attempts:
            with self.subTest(attempt=data):
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(model.objects.filter(pk=obj.pk).exists())

        response = self.client.post(
            url, {"confirm_delete": "on", "confirmation": "DELETE"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(model.objects.filter(pk=obj.pk).exists())

    def test_consent_deletion_needs_double_confirmation(self):
        self.assert_double_confirmation_required("consent", self.consent)

    def test_activity_log_deletion_needs_double_confirmation(self):
        self.assert_double_confirmation_required("activitylog", self.log)

    def test_risk_prediction_deletion_needs_double_confirmation(self):
        self.assert_double_confirmation_required("riskprediction", self.prediction)

    def test_bulk_delete_action_is_disabled_for_sensitive_models(self):
        for model_name, obj in (
            ("consent", self.consent),
            ("activitylog", self.log),
            ("riskprediction", self.prediction),
        ):
            with self.subTest(model=model_name):
                url = reverse(f"admin:analytics_{model_name}_changelist")
                response = self.client.get(url)
                self.assertNotContains(response, "Delete selected")

                response = self.client.post(
                    url,
                    {
                        "action": "delete_selected",
                        "_selected_action": [obj.pk],
                        "index": 0,
                    },
                )
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
