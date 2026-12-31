from datetime import datetime, timedelta
from unittest import mock

from django.core import mail
from django.test import RequestFactory, TestCase, override_settings

from accounts import services
from accounts.exceptions import EmailNotVerified, InvalidLink, TooManyAttempts
from accounts.models import User
from accounts.throttling import EMAIL_PER_ADDRESS, EMAIL_PER_IP, client_ip
from accounts.tokens import email_verification_token

from .base import NEW_PASSWORD, PASSWORD, AccountTestMixin


class RegistrationServiceTests(AccountTestMixin, TestCase):
    def register(self, email="asha@example.com", password=PASSWORD, ip="10.0.0.1"):
        services.register_user(email=email, password=password, first_name="Asha", ip=ip)

    def test_existing_verified_account_is_not_changed(self):
        user = self.make_user()
        self.register(password=NEW_PASSWORD)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(User.objects.count(), 1)
        self.assertIn("already have", mail.outbox[0].subject)

    def test_registering_again_cancels_the_earlier_link(self):
        """A stranger who registered first must not get in through the owner's click."""
        self.register(password=PASSWORD)
        self.register(password=NEW_PASSWORD)
        old_uid, old_token = self.emailed_uid_and_token(0)
        with self.assertRaises(InvalidLink):
            services.verify_email(uid=old_uid, token=old_token)

        uid, token = self.emailed_uid_and_token(1)
        user = services.verify_email(uid=uid, token=token)
        self.assertTrue(user.check_password(NEW_PASSWORD))

    def test_inactive_account_gets_no_email(self):
        self.make_user(verified=False, is_active=False)
        self.register()
        self.assertEqual(mail.outbox, [])

    def test_emails_to_one_address_are_limited(self):
        for _ in range(EMAIL_PER_ADDRESS.max_hits + 2):
            self.register()
        self.assertEqual(len(mail.outbox), EMAIL_PER_ADDRESS.max_hits)

    def test_emails_from_one_ip_are_limited(self):
        for number in range(EMAIL_PER_IP.max_hits):
            services.resend_verification(email=f"user{number}@example.com", ip="10.0.0.1")
        with self.assertRaises(TooManyAttempts):
            services.resend_verification(email="last@example.com", ip="10.0.0.1")
        services.resend_verification(email="last@example.com", ip="10.0.0.2")

    def test_mail_server_failure_keeps_the_account(self):
        with (
            mock.patch("accounts.services.send_mail", side_effect=OSError),
            self.assertLogs("accounts.services", level="ERROR"),
        ):
            self.register()
        self.assertTrue(User.objects.filter(email="asha@example.com").exists())


class VerificationServiceTests(AccountTestMixin, TestCase):
    def test_link_works_once(self):
        user = self.make_user(verified=False)
        services.resend_verification(email=user.email)
        uid, token = self.emailed_uid_and_token()
        services.verify_email(uid=uid, token=token)
        user.refresh_from_db()
        self.assertTrue(user.is_email_verified)
        with self.assertRaises(InvalidLink):
            services.verify_email(uid=uid, token=token)

    def test_link_expires(self):
        user = self.make_user(verified=False)
        two_days_ago = datetime.now() - timedelta(days=2)
        with mock.patch.object(type(email_verification_token), "_now", return_value=two_days_ago):
            services.resend_verification(email=user.email)
        uid, token = self.emailed_uid_and_token()
        with self.assertRaises(InvalidLink):
            services.verify_email(uid=uid, token=token)

    def test_malformed_and_foreign_links_are_rejected(self):
        first = self.make_user("first@example.com", verified=False)
        self.make_user("second@example.com", verified=False)
        services.resend_verification(email=first.email)
        _, first_token = self.emailed_uid_and_token()
        services.resend_verification(email="second@example.com")
        second_uid, _ = self.emailed_uid_and_token()
        for uid, token in [("%%%", "x"), ("bm90LWEtbnVtYmVy", "x"), (second_uid, first_token)]:
            with self.subTest(uid=uid), self.assertRaises(InvalidLink):
                services.verify_email(uid=uid, token=token)

    def test_resend_sends_nothing_to_unknown_or_verified_addresses(self):
        self.make_user()
        services.resend_verification(email="asha@example.com")
        services.resend_verification(email="nobody@example.com")
        self.assertEqual(mail.outbox, [])


class AuthenticateServiceTests(AccountTestMixin, TestCase):
    def test_unverified_user_cannot_log_in(self):
        self.make_user(verified=False)
        with self.assertRaises(EmailNotVerified):
            services.authenticate_user(
                RequestFactory().post("/"), email="asha@example.com", password=PASSWORD
            )


class ClientIpTests(TestCase):
    def request(self):
        return RequestFactory().get(
            "/", REMOTE_ADDR="10.0.0.9", HTTP_X_FORWARDED_FOR="1.1.1.1, 2.2.2.2"
        )

    def test_forwarded_header_is_ignored_without_a_trusted_proxy(self):
        self.assertEqual(client_ip(self.request()), "10.0.0.9")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_only_the_address_added_by_the_trusted_proxy_is_used(self):
        self.assertEqual(client_ip(self.request()), "2.2.2.2")
