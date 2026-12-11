"""Regression tests for the system-wide responsive layout and table-to-card behavior."""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


BASE_DIR = Path(__file__).parent
CSS_PATH = BASE_DIR / "static" / "css" / "app.css"
BASE_TEMPLATE_PATH = BASE_DIR / "templates" / "base.html"


class ResponsiveDesignTests(TestCase):
    def test_pages_declare_mobile_viewport(self):
        html = self.client.get(reverse("home"), HTTP_HOST="localhost").content.decode()
        self.assertIn('name="viewport"', html)
        self.assertIn('content="width=device-width, initial-scale=1.0"', html)

    def test_shared_layout_adds_table_card_hooks(self):
        base = BASE_TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertIn("querySelectorAll('table')", base)
        self.assertIn("classList.add('data-table')", base)
        self.assertIn("classList.add('card-table-wrap')", base)
        self.assertIn("setAttribute('data-label', label)", base)
        self.assertIn("table.classList.contains('report-table')", base)
        self.assertIn("table.closest('.report-card')", base)

    def test_css_converts_data_tables_to_cards_on_phones(self):
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 760px)", css)
        self.assertIn(".data-table thead { display: none; }", css)
        self.assertIn(".data-table tr {", css)
        self.assertIn("content: attr(data-label)", css)
        self.assertIn(".card-table-wrap {", css)
        self.assertIn(".effectiveness-table,\n  .subject-risk-table { min-width: 0; }", css)

    def test_print_restores_real_table_layout(self):
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertIn(".data-table {\n    display: table !important;", css)
        self.assertIn(".data-table thead { display: table-header-group !important; }", css)
        self.assertIn(".data-table td::before,\n  .data-table th::before { content: none !important; }", css)

    def test_app_shell_is_fluid_on_narrow_screens(self):
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertIn(".app-main, main, .card, .section, .table-wrap, .table-scroll { min-width: 0; max-width: 100%; }", css)
        self.assertIn(".topbar-title { min-width: 0; overflow: hidden; text-overflow: ellipsis;", css)
        self.assertIn(".sidebar { width: min(82vw, var(--sidebar-w)); }", css)

    def test_data_page_still_renders_a_table(self):
        user = get_user_model().objects.create_user(
            username="responsive_admin",
            password="test-pass-123",
            role=get_user_model().Role.ADMIN,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<table")
        self.assertContains(response, "Risk Level")
