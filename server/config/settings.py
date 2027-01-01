"""Fail closed unless the deployment supplies secrets and exact hosts."""

import os

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

from accounts.sms import MemorySmsProvider


def required_secret(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise ImproperlyConfigured(f"{name} must be set")
    return value


SECRET_KEY = required_secret("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = [host.strip() for host in os.environ["DJANGO_ALLOWED_HOSTS"].split(",")]
if not all(ALLOWED_HOSTS) or any("*" in h or h.startswith(".") for h in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Explicit host names required")

DEBUG = False
ROOT_URLCONF = "config.urls"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGES = [("en", "English"), ("sw", "Kiswahili")]
LANGUAGE_CODE = "en"
AUTH_USER_MODEL = "accounts.User"
INSTALLED_APPS = [
    "accounts",
    "shops",
    "audit",
    "catalog",
    "purchases",
    "ledger",
    "sales",
    "customers",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.postgres",
    "rest_framework",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.devices.DeviceSessionMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "NAME": os.getenv("POSTGRES_DB", "shop"),
        "USER": os.getenv("POSTGRES_USER", "shop_app"),
        "PASSWORD": required_secret("POSTGRES_PASSWORD"),
    }
}
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication"
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
# Django serves the JSON API and error pages. Flutter assets are built separately.
SECURE_CSP = {
    "default-src": [CSP.NONE],
    "base-uri": [CSP.NONE],
    "frame-ancestors": [CSP.NONE],
    "form-action": [CSP.NONE],
}

# No external SMS backend is configured or contacted.
LOGIN_SMS_PROVIDER = (
    MemorySmsProvider() if os.environ.get("SHOP_LOCAL_SMS") == "memory" else None
)
