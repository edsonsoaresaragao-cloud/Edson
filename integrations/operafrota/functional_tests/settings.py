"""Only synthetic test data; production uses edson_config.settings instead."""

import os
from pathlib import Path

os.environ.setdefault(
    "OPERAFROTA_SECRET_KEY",
    "synthetic-tests-only-never-production-012345678901234567890123456789",
)
os.environ.setdefault(
    "SECRET_KEY", "synthetic-tests-only-never-production-012345678901234567890123456789"
)
os.environ.setdefault("DOMAIN", "testserver")
from edson_config.settings import *  # noqa: E402,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("OPERAFROTA_TEST_DATABASE", ":memory:"),
    }
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
EMAIL_HOST = "mail-fixture.invalid"
DEFAULT_FROM_EMAIL = "fixture@example.test"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
FORCE_SCRIPT_NAME = None
OPERAFROTA_HOME = "/"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = False
SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = "/"
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:8300", "http://testserver"]
STATIC_URL = "/static/"
STATIC_ROOT = str(
    Path(__file__).resolve().parents[3] / ".cache/operafrota/functional-static"
)
MEDIA_ROOT = str(
    Path(__file__).resolve().parents[3] / ".cache/operafrota/functional-media"
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
