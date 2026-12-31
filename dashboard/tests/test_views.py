from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User


class DashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="asha@example.com",
            password="correct-Horse-battery-9",
            first_name="<b>Asha</b>",
            email_verified_at=timezone.now(),
        )

    def test_landing_page_is_public_and_responsive(self):
        response = self.client.get("/")
        self.assertContains(response, 'name="viewport"')
        self.assertContains(response, reverse("accounts:register"))

    def test_dashboard_needs_a_login(self):
        response = self.client.get("/dashboard/")
        self.assertRedirects(response, "/accounts/login/?next=/dashboard/")

    def test_dashboard_escapes_the_name(self):
        self.client.force_login(self.user)
        response = self.client.get("/dashboard/")
        self.assertContains(response, "&lt;b&gt;Asha&lt;/b&gt;")
        self.assertNotContains(response, "<b>Asha</b>")

    def test_logged_in_user_skips_the_landing_page(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get("/"), "/dashboard/")
