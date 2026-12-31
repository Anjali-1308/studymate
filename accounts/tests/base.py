import re

from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from accounts.models import User

PASSWORD = "correct-Horse-battery-9"
NEW_PASSWORD = "another-Strong-pass-7"


class AccountTestMixin:
    def setUp(self):
        super().setUp()
        # Attempt limits live in the cache, which outlives a test's transaction.
        cache.clear()

    def make_user(self, email="asha@example.com", *, verified=True, **extra):
        extra.setdefault("first_name", "Asha")
        if verified:
            extra.setdefault("email_verified_at", timezone.now())
        return User.objects.create_user(email=email, password=PASSWORD, **extra)

    def emailed_path(self, index=-1):
        """The path of the first link in a sent email."""
        return re.search(r"http://testserver(\S+)", mail.outbox[index].body).group(1)

    def emailed_uid_and_token(self, index=-1):
        return self.emailed_path(index).strip("/").split("/")[-2:]
