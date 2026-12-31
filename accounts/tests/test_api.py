from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from accounts.throttling import LOGIN_PER_ACCOUNT

from .base import NEW_PASSWORD, PASSWORD, AccountTestMixin


def url(name):
    return reverse(f"auth_api:{name}")


class AuthApiTests(AccountTestMixin, APITestCase):
    def register(self, **changes):
        data = {
            "email": "asha@example.com",
            "password": PASSWORD,
            "first_name": "Asha",
            "is_adult": True,
            **changes,
        }
        return self.client.post(url("register"), data)

    def login(self, password=PASSWORD, email="asha@example.com"):
        return self.client.post(url("login"), {"email": email, "password": password})

    def test_register_verify_login_me_logout(self):
        self.assertEqual(self.register().status_code, 202)
        response = self.login()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "email_not_verified")

        uid, token = self.emailed_uid_and_token()
        response = self.client.post(url("verify_email"), {"uid": uid, "token": token})
        self.assertEqual(response.status_code, 200)

        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get(url("me")).data["email"], "asha@example.com")
        self.assertEqual(self.client.post(url("logout")).status_code, 204)
        self.assertEqual(self.client.get(url("me")).status_code, 403)

    def test_registration_validates_input_and_ignores_admin_flags(self):
        response = self.register(password="12345678")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)
        self.assertEqual(self.register(email="bad").status_code, 400)
        self.assertIn("is_adult", self.register(is_adult=False).data)
        self.assertFalse(User.objects.exists())

        self.register(is_staff=True, is_superuser=True)
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_existing_email_gives_the_same_answer_as_a_new_one(self):
        new = self.register()
        self.make_user("taken@example.com")
        existing = self.register(email="taken@example.com")
        self.assertEqual((new.status_code, new.data), (existing.status_code, existing.data))

    def test_login_failures(self):
        self.make_user()
        for _ in range(LOGIN_PER_ACCOUNT.max_hits):
            response = self.login("wrong")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "invalid_credentials")
        self.assertEqual(self.login().status_code, 429)

    def test_private_endpoints_need_a_login(self):
        self.assertEqual(self.client.get(url("me")).status_code, 403)
        self.assertEqual(self.client.post(url("logout")).status_code, 403)

    def test_me_returns_only_the_current_user_and_no_password(self):
        self.make_user("first@example.com")
        second = self.make_user("second@example.com")
        self.client.force_login(second)
        response = self.client.get(url("me"), {"id": 1, "email": "first@example.com"})
        self.assertEqual(response.data["id"], second.pk)
        self.assertNotIn("password", response.data)

    def test_password_reset(self):
        user = self.make_user()
        self.assertEqual(
            self.client.post(url("password_reset"), {"email": user.email}).status_code, 202
        )
        uid, token = self.emailed_uid_and_token()
        data = {"uid": uid, "token": token, "new_password": "12345678"}
        response = self.client.post(url("password_reset_confirm"), data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data)

        data["new_password"] = NEW_PASSWORD
        self.assertEqual(self.client.post(url("password_reset_confirm"), data).status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        response = self.client.post(url("password_reset_confirm"), data)
        self.assertEqual(response.data["code"], "invalid_link")

    def test_password_reset_for_unknown_email_sends_nothing(self):
        response = self.client.post(url("password_reset"), {"email": "nobody@example.com"})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(mail.outbox, [])


class CsrfApiTests(AccountTestMixin, APITestCase):
    def test_anonymous_posts_need_a_csrf_token(self):
        self.make_user()
        client = APIClient(enforce_csrf_checks=True)
        data = {"email": "asha@example.com", "password": PASSWORD}
        self.assertEqual(client.post(url("login"), data).status_code, 403)

        token = client.get(url("csrf")).data["csrf_token"]
        response = client.post(url("login"), data, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
