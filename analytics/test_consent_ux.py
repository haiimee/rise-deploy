"""Consent portal should save in one click, without a reveal-then-submit step."""

from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from analytics.models import Consent, Guardian, Student


class ConsentOneStepTests(TestCase):
    def setUp(self):
        self.parent = User.objects.create_user(
            "parent_ux", "pux@rise.local", "pass", role=User.Role.PARENT
        )
        self.student = Student.objects.create(
            lrn="888888888888",
            first_name="Mia",
            last_name="Santos",
            sex=Student.Sex.FEMALE,
            birth_date=date(2010, 3, 15),
            grade_level=Student.GradeLevel.GRADE_11,
            strand=Student.Strand.HUMSS,
            section="C",
            school_year="2025-2026",
        )
        guardian = Guardian.objects.create(
            user=self.parent, relationship=Guardian.Relationship.MOTHER, phone="0917"
        )
        guardian.students.add(self.student)
        self.client.force_login(self.parent)

    def test_form_is_visible_without_a_reveal_click(self):
        html = self.client.get(reverse("consent")).content.decode()
        self.assertIn("Save consent", html)
        self.assertIn('name="is_consented"', html)
        self.assertIn('name="scope"', html)
        self.assertIn('value="%s"' % self.student.pk, html)
        self.assertNotIn("hidden = !", html)
        self.assertNotIn("Give consent", html)

    def test_existing_consent_is_prefilled(self):
        Consent.objects.create(
            student=self.student, is_consented=True, scope="On record"
        )
        html = self.client.get(reverse("consent")).content.decode()
        self.assertIn("checked", html)
        self.assertIn("On record", html)

    def test_one_post_saves_consent(self):
        response = self.client.post(
            reverse("consent"),
            {"student": self.student.pk, "is_consented": "on", "scope": "One click"},
        )
        self.assertEqual(response.status_code, 302)
        consent = Consent.objects.get(student=self.student)
        self.assertTrue(consent.is_consented)
        self.assertEqual(consent.scope, "One click")
