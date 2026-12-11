"""Regression tests for the landing page branding and interactive walkthrough."""

from django.test import TestCase
from django.urls import reverse


class LandingPageTests(TestCase):
    def get_landing(self):
        return self.client.get(reverse("home"), HTTP_HOST="localhost")

    def test_anonymous_visitor_sees_landing_page(self):
        response = self.get_landing()
        self.assertEqual(response.status_code, 200)

    def test_how_it_works_is_interactive_and_animated(self):
        html = self.get_landing().content.decode()
        self.assertIn('id="how-it-works"', html)
        self.assertIn('role="tablist"', html)
        self.assertEqual(html.count('role="tab"'), 3)
        self.assertEqual(html.count('role="tabpanel"'), 3)
        self.assertIn("function activate", html)
        self.assertIn("IntersectionObserver", html)
        self.assertIn("requestAnimationFrame", html)
        self.assertIn('class="mv-count" data-count="72"', html)

    def test_how_it_works_is_side_scrolling_carousel(self):
        html = self.get_landing().content.decode()
        self.assertIn('id="how-panels"', html)
        self.assertIn('id="how-track"', html)
        self.assertNotIn('id="how-prev"', html)
        self.assertNotIn('id="how-next"', html)
        self.assertNotIn("how-controls", html)
        self.assertNotIn("how-nav", html)
        self.assertIn("translateX", html)
        self.assertIn("touchstart", html)
        self.assertIn("touchend", html)
        self.assertIn("swipe sideways", html)

    def test_how_it_works_auto_advances(self):
        html = self.get_landing().content.decode()
        self.assertIn("AUTO_MS = 5000", html)
        self.assertIn("FIRST_MS = 600", html)
        self.assertIn("function stepAuto()", html)
        self.assertIn("function scheduleAuto(firstDelay)", html)
        self.assertIn("setTimeout(function ()", html)
        self.assertIn("scheduleAuto(true)", html)
        self.assertIn("It moves on its own", html)
        # The stepper must not stall because the pointer is resting on it.
        stepper_js = html[html.index('<script>'):html.index('var viewport = document.getElementById("guide-viewport")')]
        self.assertNotIn("mousemove", stepper_js)

    def test_carousel_css_has_slide_transition(self):
        from pathlib import Path
        css = (Path(__file__).parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".how-track {", css)
        self.assertIn("transition: transform .55s", css)
        self.assertIn("flex: 0 0 100%", css)
        self.assertIn("overflow: hidden", css)
        self.assertNotIn(".how-nav", css)

    def test_auto_demo_is_removed(self):
        html = self.get_landing().content.decode()
        self.assertNotIn("Auto demo", html)
        self.assertNotIn('id="how-play"', html)
        self.assertNotIn("setInterval", html)
        self.assertNotIn("how-play", html)

    def test_how_it_works_button_scrolls_on_same_page(self):
        html = self.get_landing().content.decode()
        self.assertIn('href="#full-guide"', html)
        self.assertIn('id="full-guide"', html)
        self.assertNotIn('href="/how-it-works/"', html)
        self.assertNotIn('target="_blank"', html)

    def test_full_guide_is_on_landing_page(self):
        html = self.get_landing().content.decode()
        self.assertIn('id="full-guide"', html)
        self.assertIn("How RISE Works — the full guide", html)
        self.assertIn("1. Data Input", html)
        self.assertIn("Technology", html)

    def test_full_guide_scrolls_and_resumes_automatically(self):
        html = self.get_landing().content.decode()
        self.assertIn('id="guide-viewport"', html)
        self.assertIn('id="guide-track"', html)
        self.assertIn('class="guide-set"', html)
        self.assertNotIn('id="guide-prev"', html)
        self.assertNotIn('id="guide-next"', html)
        self.assertNotIn("guide-controls", html)
        self.assertNotIn("guide-nav", html)
        self.assertIn("keeps moving on its own when you stop", html)
        self.assertIn("cloneNode(true)", html)
        self.assertIn("requestAnimationFrame(tick)", html)
        self.assertIn("viewport.scrollLeft", html)
        self.assertIn("function pause()", html)
        self.assertIn("function resumeSoon()", html)
        self.assertIn("IDLE_MS = 250", html)
        self.assertNotIn('mouseenter", pause', html)
        for event in ("pointerdown", "touchmove", "wheel", "mousemove", "keydown"):
            self.assertIn('"%s"' % event, html)
        self.assertEqual(html.count('class="card"'), 7)

    def test_guide_carousel_css(self):
        from pathlib import Path
        css = (Path(__file__).parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".guide-viewport {", css)
        self.assertIn("overflow-x: auto", css)
        self.assertIn("::-webkit-scrollbar", css)
        self.assertIn(".guide-track { display: flex; width: max-content", css)
        self.assertIn("cursor: grab", css)
        self.assertIn(".guide-viewport.is-dragging", css)
        self.assertNotIn("@keyframes guideMarquee", css)
        self.assertNotIn(".guide-nav", css)
        self.assertNotIn(".guide-grid", css)

    def test_landing_uses_new_school_name(self):
        html = self.get_landing().content.decode()
        self.assertIn("Guimba Senior High School", html)
        self.assertNotIn("Triala", html)

    def test_landing_has_footer_with_anchor_links(self):
        html = self.get_landing().content.decode()
        self.assertIn('class="landing-footer"', html)
        self.assertIn('footer-bottom', html)
        self.assertIn("2026 RISE", html)
        for target in ("why-rise", "how-it-works", "risk-levels", "full-guide", "top"):
            self.assertIn('href="#%s"' % target, html)
            self.assertIn('id="%s"' % target, html)

    def test_cta_is_after_full_guide(self):
        html = self.get_landing().content.decode()
        self.assertLess(html.index('id="full-guide"'), html.index('landing-cta'))

    def test_register_links_are_available_to_visitors(self):
        html = self.get_landing().content.decode()
        self.assertGreaterEqual(html.count('href="/register/"'), 2)
        self.assertIn("Create account", html)

    def test_login_page_links_to_register(self):
        response = self.client.get(reverse("login"), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/register/"')

    def test_landing_has_sticky_public_nav_and_dashboard_preview(self):
        html = self.get_landing().content.decode()
        self.assertIn('class="lp-header"', html)
        self.assertIn('class="lp-nav"', html)
        self.assertIn('aria-label="Preview of the RISE dashboard"', html)
        self.assertIn("Student risk monitor", html)
        self.assertIn("Risk score computed", html)

    def test_landing_preview_is_responsive(self):
        from pathlib import Path

        css = (Path(__file__).parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("position: sticky", css)
        self.assertIn(".landing-hero-inner {", css)
        self.assertIn("grid-template-columns: minmax(0, 1.02fr)", css)
        self.assertIn("@media (max-width: 700px)", css)
        self.assertIn(".hero-preview { display: none; }", css)


class AuthPageTests(TestCase):
    def get_html(self, name):
        response = self.client.get(reverse(name), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_login_page_has_no_how_it_works_link(self):
        html = self.get_html("login")
        self.assertNotIn("How RISE works", html)
        self.assertNotIn('href="/how-it-works/"', html)

    def test_login_page_keeps_essential_links_and_hint(self):
        html = self.get_html("login")
        self.assertIn("Username or email", html)
        self.assertIn('href="/register/"', html)
        self.assertIn('href="%s"' % reverse("password_reset"), html)
        self.assertIn('href="/"', html)
        self.assertIn("Hide password", html)
        self.assertIn("auth-field", html)

    def test_register_page_has_improved_name_email_and_role_inputs(self):
        html = self.get_html("register")
        self.assertNotIn('name="username"', html)
        self.assertIn('name="first_name"', html)
        self.assertIn('name="middle_name"', html)
        self.assertIn('name="last_name"', html)
        self.assertIn('type="email"', html)
        self.assertNotIn("<select", html)
        self.assertIn('type="radio"', html)
        self.assertIn("auth-name-grid", html)
        self.assertIn("field-hint", html)

    def test_both_auth_pages_have_password_visibility_toggles(self):
        for name in ("login", "register"):
            with self.subTest(page=name):
                html = self.get_html(name)
                self.assertIn("data-target=", html)
                self.assertIn("aria-pressed=", html)
                self.assertIn("Hide password", html)
                self.assertIn("auth-form", html)

    def test_base_provides_loading_feedback_and_reduced_motion_support(self):
        html = self.get_html("login")
        self.assertIn('id="ui-loading-status"', html)
        self.assertIn("rise-spin", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertIn("focus-visible", html)

    def test_auth_forms_use_native_validation(self):
        for name in ("login", "register"):
            with self.subTest(page=name):
                html = self.get_html(name)
                self.assertNotIn("novalidate", html)
                if name == "register":
                    self.assertIn('minlength="8"', html)
                    self.assertIn('type="email"', html)
                else:
                    # Existing accounts may predate the 8-character rule.
                    self.assertNotIn('minlength="8"', html)

