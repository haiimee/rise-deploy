"""CSV student import must apply the same typed validation as the forms."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from analytics.models import Student

CSV_HEADER = (
    "lrn,first_name,middle_name,last_name,sex,birth_date,"
    "grade_level,strand,section,school_year,enrollment_status\n"
)


class CSVImportValidationTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser(
            "csv_admin", "csv_admin@rise.local", "pass"
        )
        self.client.force_login(self.staff)
        self.url = reverse("student_import")

    def upload(self, row):
        csv_file = SimpleUploadedFile(
            "students.csv",
            (CSV_HEADER + row + "\n").encode("utf-8"),
            content_type="text/csv",
        )
        return self.client.post(self.url, {"csv_file": csv_file})

    def test_invalid_lrn_and_school_year_are_rejected(self):
        response = self.upload(
            "1234ABC,Ana,,Cruz,F,2010-01-01,11,GAS,A,2025/2026,ENROLLED"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Student.objects.count(), 0)
        self.assertContains(response, "row 2")
        self.assertContains(response, "12 digits")

    def test_valid_row_is_still_imported(self):
        response = self.upload(
            "123456789019,Ana,,Cruz,F,2010-01-01,11,GAS,A,2025-2026,ENROLLED"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(Student.objects.first().lrn, "123456789019")
