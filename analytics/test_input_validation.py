"""Regression tests for typed input validation across forms and the score API."""

from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from analytics.forms import (
    AcademicRecordForm,
    InterventionForm,
    StudentAttributeForm,
    StudentForm,
)
from analytics.models import Student


class InputValidationTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(
            lrn="123456789012",
            first_name="Ana",
            last_name="Reyes",
            sex=Student.Sex.FEMALE,
            birth_date=date(2010, 5, 20),
            grade_level=Student.GradeLevel.GRADE_11,
            strand=Student.Strand.STEM,
            section="A",
            school_year="2025-2026",
        )

    def student_data(self, **overrides):
        data = {
            "lrn": "123456789013",
            "first_name": "Ana",
            "last_name": "Reyes",
            "sex": Student.Sex.FEMALE,
            "birth_date": "2010-05-20",
            "grade_level": Student.GradeLevel.GRADE_11,
            "strand": Student.Strand.STEM,
            "section": "A",
            "school_year": "2025-2026",
            "enrollment_status": Student.EnrollmentStatus.ENROLLED,
        }
        data.update(overrides)
        return data

    def attribute_data(self, **overrides):
        data = {
            "student": self.student.pk,
            "school_year": "2025-2026",
            "term": "Q1",
            "absences": 2,
            "tardiness": 1,
            "attendance_rate": 95,
            "homework_completion": 90,
            "participation": 88,
            "conduct_grade": 90,
        }
        data.update(overrides)
        return data

    def test_lrn_must_be_exactly_12_digits(self):
        self.assertFalse(StudentForm(self.student_data(lrn="1234ABC")).is_valid())
        self.assertFalse(StudentForm(self.student_data(lrn="12345")).is_valid())
        valid = StudentForm(self.student_data())
        self.assertTrue(valid.is_valid(), valid.errors)
        html = str(valid["lrn"])
        self.assertIn('inputmode="numeric"', html)
        self.assertIn('pattern="[0-9]{12}"', html)

    def test_birth_date_cannot_be_in_the_future(self):
        future = (date.today() + timedelta(days=1)).isoformat()
        form = StudentForm(self.student_data(birth_date=future))
        self.assertFalse(form.is_valid())
        self.assertIn("birth_date", form.errors)
        html = str(StudentForm()["birth_date"])
        self.assertIn('type="date"', html)
        self.assertIn('max="', html)

    def test_school_year_must_be_consecutive_yyyy_yyyy(self):
        self.assertFalse(StudentForm(self.student_data(school_year="2024-2026")).is_valid())
        self.assertFalse(StudentForm(self.student_data(school_year="2025/2026")).is_valid())
        self.assertTrue(StudentForm(self.student_data()).is_valid())

    def test_grade_must_be_between_zero_and_one_hundred(self):
        base = {"student": self.student.pk, "subject": "Math", "school_year": "2025-2026", "term": "Q1"}
        self.assertFalse(AcademicRecordForm({**base, "grade": 101}).is_valid())
        self.assertFalse(AcademicRecordForm({**base, "grade": -1}).is_valid())
        valid = AcademicRecordForm({**base, "grade": 88.5})
        self.assertTrue(valid.is_valid(), valid.errors)
        html = str(valid["grade"])
        self.assertIn('min="0"', html)
        self.assertIn('max="100"', html)
        self.assertIn('step="0.01"', html)

    def test_counts_and_percentages_have_realistic_ranges(self):
        self.assertFalse(StudentAttributeForm(self.attribute_data(absences=-1)).is_valid())
        self.assertFalse(StudentAttributeForm(self.attribute_data(tardiness=500)).is_valid())
        for field in ("attendance_rate", "homework_completion", "participation", "conduct_grade"):
            with self.subTest(field=field):
                self.assertFalse(StudentAttributeForm(self.attribute_data(**{field: 101})).is_valid())
        valid = StudentAttributeForm(self.attribute_data())
        self.assertTrue(valid.is_valid(), valid.errors)
        for field in ("absences", "tardiness", "attendance_rate", "homework_completion"):
            with self.subTest(field=field):
                html = str(valid[field])
                self.assertIn('min="', html)
                self.assertIn('max="', html)

    def test_intervention_end_date_cannot_precede_start(self):
        base = {
            "student": self.student.pk,
            "intervention_type": "TUTORING",
            "status": "OPEN",
            "start_date": "2026-05-01",
        }
        self.assertFalse(InterventionForm({**base, "end_date": "2026-04-30"}).is_valid())
        valid = InterventionForm({**base, "end_date": "2026-05-01"})
        self.assertTrue(valid.is_valid(), valid.errors)


class ScoreApiValidationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        staff = User.objects.create_user(
            "teacher_validation", "tv@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=staff)
        self.features = {
            "absences": 0,
            "tardiness": 0,
            "attendance_rate": 98.0,
            "homework_completion": 95.0,
            "participation": 90.0,
            "conduct_grade": 90.0,
            "gwa": 94.0,
            "failed_subjects": 0,
        }

    def post(self, **overrides):
        return self.client.post(
            reverse("api:score"), {"features": {**self.features, **overrides}}, format="json"
        )

    def test_valid_features_are_accepted(self):
        self.assertEqual(self.post().status_code, 200)

    def test_out_of_range_features_are_rejected(self):
        cases = {
            "absences": -1,
            "tardiness": 400,
            "attendance_rate": 101,
            "homework_completion": -5,
            "participation": 100.01,
            "conduct_grade": 200,
            "gwa": 101,
            "failed_subjects": -1,
        }
        for field, bad_value in cases.items():
            with self.subTest(field=field):
                self.assertEqual(self.post(**{field: bad_value}).status_code, 400)

    def test_non_finite_numbers_are_rejected(self):
        for bad_value in ("nan", "inf", "-inf"):
            with self.subTest(value=bad_value):
                self.assertEqual(self.post(gwa=bad_value).status_code, 400)
