from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import User

from .base import PASSWORD, AccountTestMixin


class UserModelTests(AccountTestMixin, TestCase):
    def test_email_is_stored_in_lower_case_and_password_is_hashed(self):
        user = User.objects.create_user(email=" Asha@Example.COM ", password=PASSWORD)
        self.assertEqual(user.email, "asha@example.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_new_user_is_an_unverified_learner(self):
        user = User.objects.create_user(email="asha@example.com", password=PASSWORD)
        self.assertFalse(user.is_email_verified)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_email_is_required(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password=PASSWORD)

    def test_email_is_unique_regardless_of_case(self):
        self.make_user("asha@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_user("ASHA@example.com")

    def test_superuser_is_verified_administrator(self):
        user = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        self.assertTrue(user.is_staff and user.is_superuser and user.is_email_verified)
