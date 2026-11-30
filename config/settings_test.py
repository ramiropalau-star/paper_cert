"""Settings used by the automated test suite."""

import os
import tempfile

from .settings import *  # noqa: F403
from .settings import AppSettings

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

_test_database_url = os.environ.get("TEST_DATABASE_URL", "").strip()
if _test_database_url:
    # dj_database_url is not a dependency; parse the common postgres:// form.
    from urllib.parse import urlparse

    _parsed = urlparse(_test_database_url)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _parsed.path.lstrip("/"),
            "USER": _parsed.username or "",
            "PASSWORD": _parsed.password or "",
            "HOST": _parsed.hostname or "localhost",
            "PORT": str(_parsed.port or 5432),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

SECRET_KEY = "test-secret-key-32-chars-minimum-for-checks"
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False

_TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="paperless-test-media-")
_TEST_REPORT_ROOT = tempfile.mkdtemp(prefix="paperless-test-reports-")
_TEST_CACHE_ROOT = tempfile.mkdtemp(prefix="paperless-test-cache-")

MEDIA_ROOT = _TEST_MEDIA_ROOT

APP = AppSettings(
    {
        **APP,  # noqa: F405
        "media_root": _TEST_MEDIA_ROOT,
        "report_output_dir": _TEST_REPORT_ROOT,
        "cache_dir": _TEST_CACHE_ROOT,
        "internal_api_token": "test-internal-token",
        "n8n_processing_webhook_url": "http://n8n.test/webhook/process",
        "n8n_report_webhook_url": "http://n8n.test/webhook/report",
        "n8n_webhook_token": "test-n8n-token",
        "inbox_settle_seconds": 0.0,
        "paperless_url": "http://paperless.test",
        "paperless_ui_url": "http://paperless-ui.test",
        "paperless_token": "test-paperless-token",
        "ocr_url": "http://ocr.test",
        "ollama_url": "http://ollama.test",
        "ollama_model": "test-model",
    }
)

LOGGING["root"]["level"] = "CRITICAL"  # noqa: F405
