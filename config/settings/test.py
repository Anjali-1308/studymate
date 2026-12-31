"""Automated tests. They run on MySQL, like production."""

from .base import *  # noqa: F403

ALLOWED_HOSTS = ["testserver"]
SITE_URL = "http://testserver"
TRUSTED_PROXY_COUNT = 0
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# A fast hasher keeps the test run short. Never use it outside tests.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
# Uploads stay in memory, so tests never write to the media folder.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
# Tests never call the real AI, whatever is in .env.
GEMINI_API_KEY = ""
GEMINI_MODELS = ["model-a", "model-b"]
