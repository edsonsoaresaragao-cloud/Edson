"""Production overlay: the original Django project remains an independent app."""

import os
from copy import deepcopy
from pathlib import Path
from config.settings import *  # noqa: F403

GATEWAY_ROOT = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ["OPERAFROTA_SECRET_KEY"]
if len(SECRET_KEY) < 50:
    raise ValueError("Configure uma chave exclusiva e forte para o OperaFrota.")
DEBUG = False
LANGUAGE_CODE = "pt-br"
ALLOWED_HOSTS = [os.environ["DOMAIN"], "127.0.0.1", "localhost"]
CSRF_TRUSTED_ORIGINS = ["https://" + os.environ["DOMAIN"]]
FORCE_SCRIPT_NAME = "/operafrota"
OPERAFROTA_HOME = "/operafrota/"
ROOT_URLCONF = "edson_config.urls"
WSGI_APPLICATION = "edson_config.wsgi.application"
INSTALLED_APPS = [*INSTALLED_APPS, "corporate_access"]  # noqa: F405
INSTALLED_APPS = [
    (
        "corporate_access.admin_site.CorporateAdminConfig"
        if app == "django.contrib.admin"
        else app
    )
    for app in INSTALLED_APPS
]
MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
if "django.middleware.security.SecurityMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(0, "django.middleware.security.SecurityMiddleware")
if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
if "django.middleware.csrf.CsrfViewMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(
        MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware"),
        "django.middleware.csrf.CsrfViewMiddleware",
    )
if "django.middleware.clickjacking.XFrameOptionsMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.append("django.middleware.clickjacking.XFrameOptionsMiddleware")
auth_index = MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware")
MIDDLEWARE.insert(auth_index + 1, "corporate_access.middleware.CorporateGateMiddleware")
AUTHENTICATION_BACKENDS = ["corporate_access.backend.CorporateEmailBackend"]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
LOGIN_URL = "/operafrota/acesso/entrar/"
LOGIN_REDIRECT_URL = OPERAFROTA_HOME
LOGOUT_REDIRECT_URL = LOGIN_URL
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": "/data/db.sqlite3",
        "OPTIONS": {"timeout": 30},
    }
}
SESSION_COOKIE_NAME = "operafrota_session"
CSRF_COOKIE_NAME = "operafrota_csrf"
SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = "/operafrota/"
SESSION_COOKIE_DOMAIN = CSRF_COOKIE_DOMAIN = None
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 8 * 3600
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^(?:operafrota/)?healthz$"]
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin"
X_FRAME_OPTIONS = "DENY"
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
if os.getenv("OPERAFROTA_SMTP_SECRET_B64"):
    from corporate_access.mail_config import decode_config

    _private_mail = decode_config(os.environ["OPERAFROTA_SMTP_SECRET_B64"])
    EMAIL_HOST = _private_mail["host"]
    EMAIL_PORT = _private_mail["port"]
    EMAIL_HOST_USER = _private_mail["user"]
    EMAIL_HOST_PASSWORD = _private_mail["password"]
    DEFAULT_FROM_EMAIL = _private_mail["sender"]
    del _private_mail
else:
    EMAIL_HOST = os.getenv("SMTP_HOST", "")
    EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
    EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
    EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    DEFAULT_FROM_EMAIL = os.getenv("SMTP_FROM", "")
EMAIL_USE_SSL = EMAIL_PORT == 465
EMAIL_USE_TLS = not EMAIL_USE_SSL
EMAIL_TIMEOUT = 15
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
STATIC_URL = "/operafrota/static/"
STATIC_ROOT = "/tmp/operafrota-static"
TEMPLATES = deepcopy(TEMPLATES)  # noqa: F405
for template in TEMPLATES:
    if template["BACKEND"] == "django.template.backends.django.DjangoTemplates":
        template["DIRS"] = [
            GATEWAY_ROOT / "corporate_access" / "templates",
            *template.get("DIRS", []),
        ]
        template["OPTIONS"]["context_processors"].append(
            "imports_app.context_processors.bi_import_status"
        )
MEDIA_URL = "/operafrota/media/"
MEDIA_ROOT = "/data/media"
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"private_links": {"()": "corporate_access.logging.RedactAccessLinks"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "filters": ["private_links"]}
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.server": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
