"""Attempt limits stored in Django's cache, in fixed time windows."""

import hashlib
import time
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache


@dataclass(frozen=True)
class Limit:
    scope: str
    max_hits: int
    window: int  # seconds

    def _key(self, identifier):
        digest = hashlib.sha256(identifier.encode()).hexdigest()
        bucket = int(time.time() // self.window)
        return f"limit:{self.scope}:{bucket}:{digest}"

    def is_exceeded(self, identifier):
        return cache.get(self._key(identifier), 0) >= self.max_hits

    def hit(self, identifier):
        key = self._key(identifier)
        cache.set(key, cache.get(key, 0) + 1, timeout=self.window)

    def reset(self, identifier):
        cache.delete(self._key(identifier))


# Failed logins. The per-account limit includes the IP address, so a stranger
# cannot lock the real owner out. The per-IP limit leaves room for a classroom.
LOGIN_PER_ACCOUNT = Limit("login-account", max_hits=5, window=15 * 60)
LOGIN_PER_IP = Limit("login-ip", max_hits=50, window=15 * 60)

# Emails sent by registration, verification and password reset.
EMAIL_PER_ADDRESS = Limit("email-address", max_hits=5, window=60 * 60)
EMAIL_PER_IP = Limit("email-ip", max_hits=50, window=60 * 60)


def client_ip(request):
    """The caller's address, using X-Forwarded-For only from trusted proxies."""
    proxies = settings.TRUSTED_PROXY_COUNT
    if proxies:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
        if len(forwarded) >= proxies:
            return forwarded[-proxies].strip()
    return request.META.get("REMOTE_ADDR", "")
