from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from accounts.throttling import LOGIN_PER_ACCOUNT

from .base import NEW_PASSWORD, PASSWORD, AccountTestMixin


class RegistrationViewTests(AccountTestMixin, TestCase):
    url = "/accounts/register/"

    def data(self, **changes):
        return {
            "first_name": "Asha",
            "last_name": "",
            "email": "Asha@Example.com",
            "password1": PASSWORD,
            "password2": PASSWORD,
            "is_adult": "on",
            **changes,
        }

    def test_register_verify_and_log_in(self):
        response = self.client.post(self.url, self.data())
        self.assertRedirects(response, reverse("accounts:check_email"))
        user = User.objects.get()
        self.assertEqual(user.email, "asha@example.com")
        self.assertFalse(user.is_email_verified)
        self.assertIsNotNone(user.adult_confirmed_at)

        path = self.emailed_path()
        self.assertContains(self.client.get(path), "Verify my email")
        user.refresh_from_db()
        self.assertFalse(user.is_email_verified, "Opening the link alone must not verify")

        self.assertRedirects(self.client.post(path), reverse("accounts:login"))
        response = self.client.post(
            reverse("accounts:login"), {"username": "ASHA@example.com", "password": PASSWORD}
        )
        self.assertRedirects(response, reverse("dashboard:home"))

    def test_invalid_input_creates_nothing(self):
        cases = {
            "password2": self.data(password2="different-Pass-1"),
            "password1": self.data(password1="12345678", password2="12345678"),
            "email": self.data(email="not-an-email"),
            "first_name": self.data(first_name=""),
            "is_adult": self.data(is_adult=""),
        }
        for field, data in cases.items():
            with self.subTest(field=field):
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
        self.assertFalse(User.objects.exists())

    def test_existing_email_gives_the_same_answer_as_a_new_one(self):
        self.make_user()
        response = self.client.post(self.url, self.data())
        self.assertRedirects(response, reverse("accounts:check_email"))

    def test_extra_fields_cannot_grant_admin_access(self):
        self.client.post(self.url, self.data(is_staff="on", is_superuser="on"))
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_logged_in_user_is_sent_to_the_dashboard(self):
        self.client.force_login(self.make_user())
        self.assertRedirects(self.client.get(self.url), reverse("dashboard:home"))


class LoginViewTests(AccountTestMixin, TestCase):
    url = "/accounts/login/"

    def login(self, password=PASSWORD, email="asha@example.com", **extra):
        return self.client.post(self.url, {"username": email, "password": password, **extra})

    def test_wrong_password_and_unknown_email_look_the_same(self):
        self.make_user()
        for response in (self.login("wrong"), self.login(email="nobody@example.com")):
            self.assertContains(response, "The email or password is incorrect.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unverified_and_inactive_users_are_refused(self):
        self.make_user("new@example.com", verified=False)
        self.make_user("blocked@example.com", is_active=False)
        self.assertContains(self.login(email="new@example.com"), "Verify your email address")
        self.assertContains(self.login(email="blocked@example.com"), "incorrect")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_repeated_failures_are_blocked_even_with_the_right_password(self):
        self.make_user()
        for _ in range(LOGIN_PER_ACCOUNT.max_hits):
            self.login("wrong")
        self.assertContains(self.login(), "Too many attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_block_does_not_affect_another_address(self):
        self.make_user()
        for _ in range(LOGIN_PER_ACCOUNT.max_hits):
            self.login("wrong")
        other = Client(REMOTE_ADDR="10.9.9.9")
        response = other.post(self.url, {"username": "asha@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)

    def test_next_never_leaves_the_site(self):
        self.make_user()
        response = self.login(next="https://evil.example/")
        self.assertRedirects(response, reverse("dashboard:home"))

    def test_session_key_changes_at_login(self):
        self.make_user()
        session = self.client.session
        session["marker"] = 1
        session.save()
        before = session.session_key
        self.login()
        self.assertNotEqual(self.client.session.session_key, before)

    def test_csrf_token_is_required(self):
        response = Client(enforce_csrf_checks=True).post(self.url, {})
        self.assertEqual(response.status_code, 403)

    def test_logout_needs_post(self):
        self.client.force_login(self.make_user())
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), self.url)
        self.assertNotIn("_auth_user_id", self.client.session)


class PasswordResetViewTests(AccountTestMixin, TestCase):
    def request_reset(self, email="asha@example.com"):
        return self.client.post(reverse("accounts:password_reset"), {"email": email})

    def submit(self, client, path):
        form_page = client.get(path, follow=True)
        return client.post(
            form_page.request["PATH_INFO"],
            {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
        )

    def test_reset_changes_password_verifies_email_and_ends_sessions(self):
        user = self.make_user(verified=False)
        other_device = Client()
        other_device.force_login(user)

        self.assertRedirects(self.request_reset(), reverse("accounts:password_reset_sent"))
        path = self.emailed_path()
        self.assertRedirects(self.submit(self.client, path), reverse("accounts:login"))

        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertTrue(user.is_email_verified)
        self.assertEqual(other_device.get(reverse("dashboard:home")).status_code, 302)
        self.assertContains(Client().get(path, follow=True), "This link does not work")

    def test_unknown_email_gives_the_same_answer_and_sends_nothing(self):
        response = self.request_reset("nobody@example.com")
        self.assertRedirects(response, reverse("accounts:password_reset_sent"))
        self.assertEqual(mail.outbox, [])


class AdminAccessTests(AccountTestMixin, TestCase):
    def test_learner_cannot_open_the_admin_site(self):
        self.client.force_login(self.make_user())
        for name in ("admin:index", "admin:accounts_user_changelist"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("admin:login"), response["Location"])

    def test_admin_login_applies_staff_and_verification_rules(self):
        self.make_user("learner@example.com")
        self.make_user("staff@example.com", is_staff=True, verified=False)
        for email, message in (
            ("learner@example.com", "cannot open the admin site"),
            ("staff@example.com", "Verify your email address"),
        ):
            with self.subTest(email=email):
                response = self.client.post(
                    reverse("admin:login"), {"username": email, "password": PASSWORD}
                )
                self.assertContains(response, message)

    def test_administrator_can_manage_users(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        learner = self.make_user()
        response = self.client.post(
            reverse("admin:login"), {"username": admin.email, "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 302)
        self.assertContains(
            self.client.get(reverse("admin:accounts_user_changelist")), learner.email
        )
        for url in (
            reverse("admin:accounts_user_add"),
            reverse("admin:accounts_user_change", args=[learner.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_administrator_can_add_a_user(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        self.client.force_login(admin)
        self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "Added@Example.com",
                "usable_password": "true",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertTrue(User.objects.filter(email="added@example.com").exists())
