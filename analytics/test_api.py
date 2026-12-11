from datetime import date

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User

from .models import RiskPrediction, Student


class Phase4ApiPermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.staff = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.student_user = User.objects.create_user(
            "juan", "j@rise.local", "pass", role=User.Role.STUDENT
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
            user=self.student_user,
        )

    def test_anonymous_cannot_access_students_list(self):
        response = self.client.get(reverse("api:students-list"))
        self.assertEqual(response.status_code, 403)

    def test_non_staff_cannot_access_students_list(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.get(reverse("api:students-list"))
        self.assertEqual(response.status_code, 403)

    def test_non_staff_cannot_post_score(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.post(reverse("api:score"), {})
        self.assertEqual(response.status_code, 403)

    def test_staff_can_access_students_list(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(reverse("api:students-list"))
        self.assertEqual(response.status_code, 200)


class Phase4ApiStudentsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.staff = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=self.staff)
        self.student = Student.objects.create(
            lrn="136400000002",
            first_name="Ana",
            last_name="Cruz",
            sex="F",
            birth_date=date(2008, 2, 2),
            grade_level="11",
            strand="ABM",
            section="Keynes",
            school_year="2025-2026",
        )
        RiskPrediction.objects.create(
            student=self.student,
            school_year="2025-2026",
            term="Q2",
            risk_level="MODERATE",
            risk_score=55.0,
            probability=0.55,
            model_version="1.0.0",
        )
        self.staff.taught_students.add(self.student)

    def test_students_list_shape(self):
        response = self.client.get(reverse("api:students-list"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("count", payload)
        self.assertIn("results", payload)
        item = payload["results"][0]
        self.assertIn("lrn", item)
        self.assertEqual(item["lrn"], "136400000002")
        self.assertIn("full_name", item)
        self.assertEqual(item["full_name"], "Ana Cruz")
        self.assertIn("strand", item)
        self.assertIn("section", item)
        self.assertIn("latest_prediction", item)

    def test_students_detail_includes_latest_prediction(self):
        response = self.client.get(
            reverse("api:students-detail", args=[self.student.pk])
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["lrn"], "136400000002")
        prediction = payload["latest_prediction"]
        self.assertEqual(prediction["risk_level"], "MODERATE")
        self.assertEqual(prediction["risk_score"], 55.0)
        self.assertEqual(prediction["model_version"], "1.0.0")

    def test_students_detail_unknown_returns_404(self):
        response = self.client.get(reverse("api:students-detail", args=[99999]))
        self.assertEqual(response.status_code, 404)


class Phase4ApiPredictionsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.staff = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=self.staff)
        self.high_student = Student.objects.create(
            lrn="136400000003",
            first_name="High",
            last_name="Risk",
            sex="M",
            birth_date=date(2008, 3, 3),
            grade_level="12",
            strand="HUMSS",
            section="Rizal",
            school_year="2025-2026",
        )
        self.low_student = Student.objects.create(
            lrn="136400000004",
            first_name="Safe",
            last_name="Student",
            sex="F",
            birth_date=date(2008, 4, 4),
            grade_level="12",
            strand="GAS",
            section="Bonifacio",
            school_year="2025-2026",
        )
        RiskPrediction.objects.create(
            student=self.high_student,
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
            risk_score=10.0,
            probability=0.10,
            model_version="1.0.0",
        )
        self.staff.taught_students.add(self.high_student, self.low_student)

    def test_risk_filter_returns_only_requested_level(self):
        response = self.client.get(reverse("api:predictions-list"), {"risk": "HIGH"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()["results"]
        self.assertTrue(payload)
        self.assertTrue(all(row["risk_level"] == "HIGH" for row in payload))
        self.assertEqual({row["student"] for row in payload}, {self.high_student.pk})

    def test_predictions_sorted_by_probability_descending(self):
        response = self.client.get(reverse("api:predictions-list"))
        self.assertEqual(response.status_code, 200)
        values = [row["probability"] for row in response.json()["results"]]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_invalid_risk_filter_returns_400(self):
        response = self.client.get(reverse("api:predictions-list"), {"risk": "URGENT"})
        self.assertEqual(response.status_code, 400)


class Phase4ApiSchoolSummaryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.staff = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=self.staff)
        self.high_student = Student.objects.create(
            lrn="136400000005",
            first_name="One",
            last_name="AtRisk",
            sex="M",
            birth_date=date(2008, 5, 5),
            grade_level="11",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        self.low_student = Student.objects.create(
            lrn="136400000006",
            first_name="Two",
            last_name="Enrolled",
            sex="F",
            birth_date=date(2008, 6, 6),
            grade_level="12",
            strand="STEM",
            section="Galileo",
            school_year="2025-2026",
        )
        for student, level, score, prob in [
            (self.high_student, "HIGH", 90.0, 0.9),
            (self.low_student, "LOW", 5.0, 0.05),
        ]:
            RiskPrediction.objects.create(
                student=student,
                school_year="2025-2026",
                term="Q2",
                risk_level=level,
                risk_score=score,
                probability=prob,
                model_version="1.0.0",
            )
        self.staff.taught_students.add(self.high_student, self.low_student)

    def test_school_summary_risk_totals(self):
        response = self.client.get(reverse("api:school-summary"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total_students"], 2)
        self.assertEqual(payload["by_risk"]["HIGH"], 1)
        self.assertEqual(payload["by_risk"]["LOW"], 1)

    def test_school_summary_by_strand(self):
        response = self.client.get(reverse("api:school-summary"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        stem = [row for row in payload["by_strand"] if row["strand"] == "STEM"][0]
        self.assertEqual(stem["total"], 2)
        self.assertEqual(stem["high"], 1)


class Phase4ApiScoreTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.staff = User.objects.create_user(
            "teacher", "t@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=self.staff)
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
        self.at_risk_features = {
            "absences": 9,
            "tardiness": 6,
            "attendance_rate": 72.0,
            "homework_completion": 40.0,
            "participation": 35.0,
            "conduct_grade": 78.0,
            "gwa": 74.0,
            "failed_subjects": 3,
        }

    def test_score_returns_probability_and_risk(self):
        response = self.client.post(
            reverse("api:score"), {"features": self.features}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("probability", payload)
        self.assertIn("risk_level", payload)
        self.assertIn("risk_score", payload)
        self.assertGreaterEqual(payload["probability"], 0.0)
        self.assertLessEqual(payload["probability"], 1.0)

    def test_score_clean_student_is_low_risk(self):
        response = self.client.post(
            reverse("api:score"), {"features": self.features}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["risk_level"], "LOW")
        self.assertEqual(payload["risk_score"], round(payload["probability"] * 100, 2))

    def test_score_at_risk_student_is_high_risk(self):
        response = self.client.post(
            reverse("api:score"), {"features": self.at_risk_features}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["risk_level"], "HIGH")

    def test_score_missing_field_returns_400(self):
        features = dict(self.features)
        del features["gwa"]
        response = self.client.post(
            reverse("api:score"), {"features": features}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_score_non_numeric_returns_400(self):
        features = dict(self.features)
        features["gwa"] = "not-a-number"
        response = self.client.post(
            reverse("api:score"), {"features": features}, format="json"
        )
        self.assertEqual(response.status_code, 400)


class ApiSecurityConfigTests(SimpleTestCase):
    def test_session_authentication_only(self):
        classes = settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]
        self.assertEqual(
            classes, ["rest_framework.authentication.SessionAuthentication"]
        )

    def test_default_throttling_enabled(self):
        classes = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_CLASSES", [])
        self.assertIn("rest_framework.throttling.AnonRateThrottle", classes)
        self.assertIn("rest_framework.throttling.UserRateThrottle", classes)


class ApiRateLimitTests(TestCase):
    """Rate limiting for authenticated API traffic.

    ``SimpleRateThrottle`` binds ``THROTTLE_RATES`` to ``api_settings`` at
    import time, so ``override_settings(REST_FRAMEWORK=...)`` cannot change the
    rates a view already holds. The rates are patched on the throttle classes
    directly instead, which is what DRF's own throttle tests do.
    """

    USER_RATE = "3/min"

    def setUp(self):
        from rest_framework.throttling import UserRateThrottle

        self.client = APIClient()
        cache.clear()
        self._original_rates = UserRateThrottle.THROTTLE_RATES
        UserRateThrottle.THROTTLE_RATES = {
            **self._original_rates,
            "user": self.USER_RATE,
        }
        self.addCleanup(self._restore_rates)

    def _restore_rates(self):
        from rest_framework.throttling import UserRateThrottle

        UserRateThrottle.THROTTLE_RATES = self._original_rates
        cache.clear()

    def test_authenticated_requests_are_rate_limited(self):
        teacher = User.objects.create_user(
            "throttle_t", "tt@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=teacher)
        statuses = [self.client.get(reverse("api:students-list")).status_code for _ in range(6)]
        self.assertEqual(statuses, [200, 200, 200, 429, 429, 429])

    def test_expensive_score_endpoint_shares_user_rate_limit(self):
        # The costly scorer draws from the same per-user budget.
        teacher = User.objects.create_user(
            "throttle_score", "ts@rise.local", "pass", role=User.Role.TEACHER
        )
        self.client.force_authenticate(user=teacher)
        payload = {
            "features": {
                "absences": 0,
                "tardiness": 0,
                "attendance_rate": 98.0,
                "homework_completion": 95.0,
                "participation": 90.0,
                "conduct_grade": 90.0,
                "gwa": 94.0,
                "failed_subjects": 0,
            }
        }
        statuses = [
            self.client.post(reverse("api:score"), payload, format="json").status_code
            for _ in range(4)
        ]
        self.assertEqual(statuses[:3], [200, 200, 200])
        self.assertEqual(statuses[3], 429)

    def test_anonymous_requests_are_blocked_by_permissions_not_throttles(self):
        # DRF raises NotAuthenticated from permission_denied before
        # check_throttles runs, so anonymous probes are rejected with 403 for
        # the staff-only API regardless of the anon rate. Anonymous abuse is
        # handled by LoginRateLimitMiddleware on the real anonymous surface.
        statuses = [self.client.get(reverse("api:students-list")).status_code for _ in range(6)]
        self.assertEqual(statuses, [403] * 6)
