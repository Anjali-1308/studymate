"""Local development."""

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
# Emails, including verification links, are printed in the runserver terminal.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
