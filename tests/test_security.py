import re
from unittest import mock

from django.test import Client, SimpleTestCase, TestCase
from django.urls import URLPattern, get_resolver, reverse
from django.utils import timezone

from accounts.models import User
from config.middleware import CONTENT_SECURITY_POLICY

from .translatable import ROOT

# Everything else needs a login. Think twice before adding a line here.
PUBLIC = {
    "dashboard:landing",
    "accounts:register",
    "accounts:check_email",
    "accounts:verify_email",
    "accounts:resend_verification",
    "accounts:login",
    "accounts:logout",
    "accounts:set_language",
    "accounts:password_reset",
    "accounts:password_reset_sent",
    "accounts:password_reset_confirm",
    "notifications:email_off",
    "auth_api:csrf",
    "auth_api:register",
    "auth_api:verify_email",
    "auth_api:resend_verification",
    "auth_api:login",
    "auth_api:password_reset",
    "auth_api:password_reset_confirm",
}


def addresses(patterns=None, namespace="", converters=None):
    """The name and an example path of every address outside the admin site."""
    for item in patterns or get_resolver().url_patterns:
        found = {**(converters or {}), **item.pattern.converters}
        if isinstance(item, URLPattern):
            values = {
                name: 1 if type(converter).__name__ == "IntConverter" else "x"
                for name, converter in found.items()
            }
            name = f"{namespace}{item.name}"
            yield name, reverse(name, kwargs=values)
        elif item.namespace != "admin":
            inner = f"{namespace}{item.namespace}:" if item.namespace else namespace
            yield from addresses(item.url_patterns, inner, found)


class EveryAddressTests(TestCase):
    def test_visitors_reach_only_the_public_addresses(self):
        found = dict(addresses())
        self.assertGreater(len(found), 80)
        self.assertEqual(PUBLIC - set(found), set())
        login = reverse("accounts:login")
        for name, path in found.items():
            if name in PUBLIC:
                continue
            for method in ("get", "post", "patch", "delete"):
                with self.subTest(name=name, method=method):
                    response = getattr(self.client, method)(path)
                    if response.status_code == 302:
                        self.assertTrue(response["Location"].startswith(f"{login}?next="))
                    else:
                        self.assertEqual(response.status_code, 403)

    def test_changes_need_a_csrf_token(self):
        user = User.objects.create_user(
            email="asha@example.com", password="x", email_verified_at=timezone.now()
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        for name, path in addresses():
            with self.subTest(name=name):
                response = client.post(path, "{}", content_type="application/json")
                self.assertEqual(response.status_code, 403)


class HeaderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="asha@example.com", password="x", email_verified_at=timezone.now()
        )

    def test_every_page_has_a_content_security_policy(self):
        for path in ("/", "/accounts/login/", "/admin/login/", "/missing/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response["Content-Security-Policy"], CONTENT_SECURITY_POLICY)
                self.assertEqual(response["X-Frame-Options"], "DENY")
                self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_private_pages_are_not_stored(self):
        self.assertNotIn("no-store", self.client.get("/").get("Cache-Control", ""))
        self.client.force_login(self.user)
        self.assertIn("no-store", self.client.get("/dashboard/")["Cache-Control"])
        self.assertIn("no-store", self.client.get("/api/v1/progress/")["Cache-Control"])

    def test_headers_are_plain_text(self):
        """Test clients accept other types, but the development server answers with an error."""
        self.client.force_login(self.user)
        # The first page creates the profile, the second one loads it.
        for _ in range(2):
            response = self.client.get("/dashboard/")
            for name, value in response.items():
                with self.subTest(name=name):
                    self.assertIs(type(value), str)

    def test_only_the_microphone_of_this_site_is_allowed(self):
        policy = self.client.get("/")["Permissions-Policy"]
        self.assertIn("microphone=(self)", policy)
        self.assertIn("camera=()", policy)

    def test_friendly_pages_for_refused_requests(self):
        self.client.force_login(self.user)
        response = self.client.get("/manage/")
        self.assertContains(response, "You do not have permission", status_code=403)
        client = Client(enforce_csrf_checks=True)
        response = client.post("/accounts/login/", {})
        self.assertContains(response, "The page was open for too long", status_code=403)

    def test_the_api_has_a_limit(self):
        self.client.force_login(self.user)
        with mock.patch("rest_framework.throttling.UserRateThrottle.get_rate", lambda _: "2/min"):
            codes = [self.client.get("/api/v1/progress/").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class TemplateTests(SimpleTestCase):
    def test_no_inline_scripts(self):
        """The content security policy would block them."""
        for path in ROOT.rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.relative_to(ROOT)):
                for tag in re.findall(r"<script[^>]*>", text):
                    self.assertIn(" src=", tag)
                self.assertNotRegex(text, r"\son[a-z]+=[\"']")
                self.assertNotIn("javascript:", text)

    def test_foreign_files_are_checked(self):
        for path in ROOT.rglob("*.html"):
            for tag in re.findall(r"<(?:script|link)[^>]*https://[^>]*>", path.read_text("utf-8")):
                with self.subTest(path=path.relative_to(ROOT)):
                    self.assertIn("integrity=", tag)
