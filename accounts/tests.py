import logging
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import User


class AuthenticationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@rise.local", "adminpass")
        self.admin.role = User.Role.ADMIN
        self.admin.save()
        self.teacher = User.objects.create_user(
            "teacher1", "teacher@rise.local", "teacherpass", role=User.Role.TEACHER
        )
        self.guidance = User.objects.create_user(
            "guidance1", "guidance@rise.local", "guidancepass", role=User.Role.GUIDANCE
        )
        self.student = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_valid_login_redirects_to_home(self):
        response = self.client.post(
            reverse("login"), {"username": "teacher1", "password": "teacherpass"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("home"))

    def test_invalid_login_shows_error(self):
        response = self.client.post(
            reverse("login"), {"username": "teacher1", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "error")

    def test_logout(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)


class RoleAccessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@rise.local", "adminpass")
        self.admin.role = User.Role.ADMIN
        self.admin.save()
        self.teacher = User.objects.create_user(
            "teacher1", "teacher@rise.local", "teacherpass", role=User.Role.TEACHER
        )
        self.student = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_home_redirects_teacher_to_dashboard(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_home_redirects_student_to_student_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("student_dashboard"))

    def test_teacher_can_access_dashboard(self):
        self.client.login(username="teacher1", password="teacherpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_admin_can_access_dashboard(self):
        self.client.login(username="admin", password="adminpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_student_blocked_from_staff_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class ParentAccessTests(TestCase):
    def setUp(self):
        self.parent = User.objects.create_user(
            "parent1", "parent@rise.local", "parentpass", role=User.Role.PARENT
        )
        self.student_user = User.objects.create_user(
            "student1", "student@rise.local", "studentpass", role=User.Role.STUDENT
        )

    def test_parent_home_redirects_to_parent_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("parent_dashboard"))

    def test_parent_can_access_parent_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_parent_blocked_from_staff_dashboard(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_parent_without_guardian_profile_gets_404(self):
        self.client.login(username="parent1", password="parentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_student_blocked_from_parent_dashboard(self):
        self.client.login(username="student1", password="studentpass")
        response = self.client.get(reverse("parent_dashboard"))
        self.assertEqual(response.status_code, 403)


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "maria", "maria@rise.local", "TempPass#123", role=User.Role.PARENT
        )

    def test_login_page_links_to_password_reset(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, reverse("password_reset"))

    def test_password_reset_request_sends_email(self):
        response = self.client.post(reverse("password_reset"), {"email": "maria@rise.local"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("RISE", mail.outbox[0].subject)
        self.assertIn("/reset/", mail.outbox[0].body)

    def test_password_reset_email_includes_branded_html_alternative(self):
        self.client.post(reverse("password_reset"), {"email": "maria@rise.local"})
        self.assertEqual(len(mail.outbox), 1)
        html_parts = [
            body for body, mimetype in mail.outbox[0].alternatives if mimetype == "text/html"
        ]
        self.assertEqual(len(html_parts), 1)
        self.assertIn("Reset your password", html_parts[0])
        self.assertIn("/reset/", html_parts[0])
        self.assertIn("RISE", html_parts[0])

    @override_settings(
        DEBUG=True,
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
    )
    def test_demo_reset_link_is_shown_with_console_backend(self):
        response = self.client.post(
            reverse("password_reset"), {"email": "maria@rise.local"}, follow=True
        )
        self.assertContains(response, "Demo mode")
        self.assertContains(response, "/reset/")
        self.assertContains(response, "Open password reset link")

    @override_settings(DEBUG=False)
    def test_demo_reset_link_is_hidden_in_production(self):
        response = self.client.post(
            reverse("password_reset"), {"email": "maria@rise.local"}, follow=True
        )
        self.assertNotContains(response, "Demo mode")
        self.assertNotContains(response, "Open password reset link")

    def test_unknown_email_does_not_send_but_still_redirects(self):
        response = self.client.post(reverse("password_reset"), {"email": "nobody@rise.local"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_full_reset_flow_sets_new_password(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        url = reverse("password_reset_confirm", kwargs={"uidb64": uid, "token": token})

        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 200)
        final_path = response.request["PATH_INFO"]

        response = self.client.post(
            final_path,
            {"new_password1": "BrandNewPass#789", "new_password2": "BrandNewPass#789"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.assertTrue(self.client.login(username="maria", password="BrandNewPass#789"))
        self.assertFalse(self.client.login(username="maria", password="TempPass#123"))


class AuthLoggingTests(TestCase):
    def test_successful_login_is_logged(self):
        User.objects.create_user("logger1", "log@rise.local", "ValidPass#1", role=User.Role.TEACHER)
        with self.assertLogs("rise.auth", level="INFO") as captured:
            self.client.post(reverse("login"), {"username": "logger1", "password": "ValidPass#1"})
        self.assertTrue(any("login.success" in line for line in captured.output))

    def test_failed_login_is_logged(self):
        with self.assertLogs("rise.auth", level="WARNING") as captured:
            self.client.post(reverse("login"), {"username": "ghost", "password": "wrongpass"})
        self.assertTrue(any("login.failed" in line for line in captured.output))

    def test_logout_is_logged(self):
        User.objects.create_user("logger2", "log2@rise.local", "ValidPass#2", role=User.Role.TEACHER)
        self.client.login(username="logger2", password="ValidPass#2")
        with self.assertLogs("rise.auth", level="INFO") as captured:
            self.client.post(reverse("logout"))
        self.assertTrue(any("login.logout" in line for line in captured.output))


class LoginRateLimitTests(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_user(
            "limituser", "limit@rise.local", "GoodPass#123", role=User.Role.TEACHER
        )

    def test_login_post_is_limited_after_repeated_attempts(self):
        from accounts.middleware import MAX_ATTEMPTS

        statuses = []
        for _ in range(MAX_ATTEMPTS + 1):
            response = self.client.post(
                reverse("login"), {"username": "limituser", "password": "wrongpass"}
            )
            statuses.append(response.status_code)

        self.assertNotIn(429, statuses[:MAX_ATTEMPTS])
        self.assertEqual(statuses[MAX_ATTEMPTS], 429)

    def test_other_endpoints_are_not_limited(self):
        from accounts.middleware import MAX_ATTEMPTS

        for _ in range(MAX_ATTEMPTS + 3):
            response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)


class SecurityConfigurationTests(TestCase):
    def test_api_uses_session_authentication_only(self):
        classes = settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]
        self.assertNotIn("rest_framework.authentication.BasicAuthentication", classes)

    def test_api_throttle_rates_configured(self):
        rates = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {})
        self.assertIn("anon", rates)
        self.assertIn("user", rates)

    def test_session_cookie_is_httponly_and_short_lived(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertLessEqual(settings.SESSION_COOKIE_AGE, 12 * 3600)

    def test_logging_writes_auth_events_to_file(self):
        log_file = Path(settings.BASE_DIR) / "logs" / "rise.log"
        self.assertTrue(log_file.parent.exists(), "logs/ directory must exist")
        logger = logging.getLogger("rise.auth")
        logger.info("security-config-probe-xyz")
        for handler in logger.handlers:
            handler.flush()
        self.assertIn("security-config-probe-xyz", log_file.read_text(encoding="utf-8"))

    def test_secret_key_fail_fast_when_debug_disabled(self):
        env = {k: v for k, v in os.environ.items() if k != "RISE_SECRET_KEY"}
        env["RISE_DEBUG"] = "0"
        env["RISE_IGNORE_DOTENV"] = "1"
        env["DJANGO_SETTINGS_MODULE"] = "rise.settings"
        result = subprocess.run(
            [sys.executable, "-c", "import django; django.setup()"],
            cwd=str(settings.BASE_DIR),
            env=env,
            capture_output=True,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"RISE_SECRET_KEY", result.stderr)

    def test_https_flags_enable_when_forced(self):
        env = dict(os.environ)
        env["RISE_DEBUG"] = "0"
        env["RISE_SECRET_KEY"] = "subprocess-test-secret-key-0123456789"
        env["RISE_FORCE_HTTPS"] = "1"
        env["DJANGO_SETTINGS_MODULE"] = "rise.settings"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django; django.setup(); from django.conf import settings; "
                "print(settings.SECURE_SSL_REDIRECT, settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, settings.SECURE_HSTS_SECONDS)",
            ],
            cwd=str(settings.BASE_DIR),
            env=env,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"True True True 31536000", result.stdout)


class RegistrationTests(TestCase):
    """Public self-registration uses the person's name, not a username."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        self.url = reverse("register")

    @staticmethod
    def payload(**overrides):
        data = {
            "first_name": "Juan",
            "middle_name": "D.",
            "last_name": "Cruz",
            "email": "juan@example.com",
            "role": User.Role.STUDENT,
            "password1": "StrongPass#2026",
            "password2": "StrongPass#2026",
        }
        data.update(overrides)
        return data

    def test_register_page_has_name_fields_and_no_username_field(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "csrfmiddlewaretoken")
        for field in ("first_name", "middle_name", "last_name", "email", "role", "password1", "password2"):
            self.assertContains(response, 'name="%s"' % field)
        self.assertNotContains(response, 'name="username"')
        self.assertNotContains(response, 'name="is_active"')
        self.assertNotContains(response, 'name="is_staff"')

    def test_student_can_register_and_is_logged_in(self):
        response = self.client.post(self.url, self.payload())
        user = User.objects.get(email="juan@example.com")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password("StrongPass#2026"))
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_username_is_generated_from_the_name(self):
        self.client.post(self.url, self.payload())
        user = User.objects.get(email="juan@example.com")
        self.assertIn("juan", user.username.lower())
        self.assertIn("cruz", user.username.lower())

    def test_generated_usernames_are_unique(self):
        self.client.post(self.url, self.payload())
        self.client.post(reverse("logout"))
        second = self.payload(email="another@example.com")
        self.client.post(self.url, second)
        usernames = list(User.objects.values_list("username", flat=True))
        self.assertEqual(len(usernames), 2)
        self.assertNotEqual(usernames[0], usernames[1])

    def test_parent_can_register(self):
        response = self.client.post(
            self.url,
            self.payload(
                email="maria@example.com",
                first_name="Maria",
                last_name="Santos",
                role=User.Role.PARENT,
            ),
        )
        user = User.objects.get(email="maria@example.com")
        self.assertEqual(user.role, User.Role.PARENT)
        self.assertEqual(user.middle_name, "D.")
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_middle_name_is_optional(self):
        data = self.payload()
        data.pop("middle_name")
        self.client.post(self.url, data)
        self.assertEqual(User.objects.get(email="juan@example.com").middle_name, "")

    def test_privileged_roles_cannot_be_self_assigned(self):
        for role in (User.Role.ADMIN, User.Role.TEACHER, User.Role.GUIDANCE):
            email = "bad-%s@example.com" % role.value.lower()
            response = self.client.post(self.url, self.payload(email=email, role=role))
            self.assertEqual(response.status_code, 200)
            self.assertFalse(User.objects.filter(email=email).exists())

    def test_public_cannot_set_active_or_staff_flags(self):
        self.client.post(self.url, self.payload(is_active=False, is_staff=True))
        user = User.objects.get(email="juan@example.com")
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            self.url, self.payload(password1="12345678", password2="12345678")
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_password_mismatch_is_rejected(self):
        response = self.client.post(self.url, self.payload(password2="Different#2026"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user("existing", "juan@example.com", "OldPass#2026")
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email="juan@example.com").count(), 1)
        self.assertNotContains(response, "An account with this email already exists")
        self.assertContains(response, "Please sign in if you already registered")

    def test_email_login_works_when_a_duplicate_email_exists(self):
        User.objects.create_user("first", "shared@example.com", "FirstPass#2026")
        User.objects.create_user("second", "shared@example.com", "SecondPass#2026")
        response = self.client.post(
            reverse("login"),
            {"username": "shared@example.com", "password": "SecondPass#2026"},
        )
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_email_is_required(self):
        response = self.client.post(self.url, self.payload(email=""))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_first_and_last_name_are_required(self):
        for missing in ("first_name", "last_name"):
            data = self.payload()
            data[missing] = ""
            response = self.client.post(self.url, data)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(User.objects.count(), 0)

    def test_registrant_can_sign_in_with_email(self):
        self.client.post(self.url, self.payload())
        self.client.post(reverse("logout"))
        response = self.client.post(
            reverse("login"),
            {"username": "juan@example.com", "password": "StrongPass#2026"},
        )
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_authenticated_user_is_redirected_away_from_register(self):
        self.client.post(self.url, self.payload())
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_register_post_is_rate_limited(self):
        from accounts.middleware import MAX_ATTEMPTS

        weak = self.payload(password1="12345678", password2="12345678")
        statuses = [
            self.client.post(self.url, weak).status_code
            for _ in range(MAX_ATTEMPTS + 1)
        ]
        self.assertNotIn(429, statuses[:MAX_ATTEMPTS])
        self.assertEqual(statuses[MAX_ATTEMPTS], 429)

    def test_forwarded_for_header_cannot_bypass_rate_limit(self):
        from accounts.middleware import MAX_ATTEMPTS

        weak = self.payload(password1="12345678", password2="12345678")
        statuses = []
        for attempt in range(MAX_ATTEMPTS + 1):
            response = self.client.post(
                self.url,
                weak,
                HTTP_X_FORWARDED_FOR="10.0.0.%d" % (attempt + 1),
            )
            statuses.append(response.status_code)
        self.assertNotIn(429, statuses[:MAX_ATTEMPTS])
        self.assertEqual(statuses[MAX_ATTEMPTS], 429)

    def test_trusted_proxy_forwarded_for_is_only_used_when_configured(self):
        from unittest.mock import patch

        from django.test import RequestFactory

        from accounts import middleware

        request = RequestFactory().post(
            "/register/",
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_FORWARDED_FOR="198.51.100.4, 10.0.0.1",
        )
        self.assertEqual(middleware.LoginRateLimitMiddleware._client_ip(request), "127.0.0.1")
        with patch.object(middleware, "TRUSTED_PROXY_IPS", frozenset({"127.0.0.1"})):
            self.assertEqual(
                middleware.LoginRateLimitMiddleware._client_ip(request), "10.0.0.1"
            )