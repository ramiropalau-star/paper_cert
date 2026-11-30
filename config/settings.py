"""Django settings driven by environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(environ: Mapping[str, str], name: str, default: bool = False) -> bool:
    raw = environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(environ: Mapping[str, str], name: str, default: int) -> int:
    raw = environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def env_float(environ: Mapping[str, str], name: str, default: float) -> float:
    raw = environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def env_list(environ: Mapping[str, str], name: str, default: str = "") -> list[str]:
    raw = environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def read_app_settings(environ: Mapping[str, str] | None = None) -> dict[str, object]:
    """Return the application settings derived from an environment mapping."""
    source: Mapping[str, str] = os.environ if environ is None else environ
    return {
        "upload_max_bytes": env_int(source, "APP_UPLOAD_MAX_BYTES", 25 * 1024 * 1024),
        "request_max_bytes": env_int(source, "APP_REQUEST_MAX_BYTES", 100 * 1024 * 1024),
        "pdf_max_pages": env_int(source, "APP_PDF_MAX_PAGES", 100),
        "embedded_text_min_chars": env_int(source, "APP_EMBEDDED_TEXT_MIN_CHARS", 30),
        "ocr_min_text_chars": env_int(source, "APP_OCR_MIN_TEXT_CHARS", 30),
        "ocr_low_confidence_threshold": env_float(source, "APP_OCR_LOW_CONFIDENCE_THRESHOLD", 0.55),
        "ocr_languages": env_list(source, "APP_OCR_LANGUAGES", "eng,spa"),
        "ocr_url": source.get("APP_OCR_URL", "http://ocr:8000"),
        "ocr_timeout_seconds": env_float(source, "APP_OCR_TIMEOUT_SECONDS", 660.0),
        "ocr_retries": env_int(source, "APP_OCR_RETRIES", 2),
        "ollama_url": source.get("APP_OLLAMA_URL", "http://ollama:11434"),
        "ollama_model": source.get("APP_OLLAMA_MODEL", "qwen2.5:7b-instruct"),
        "ollama_timeout_seconds": env_float(source, "APP_OLLAMA_TIMEOUT_SECONDS", 180.0),
        "ollama_retries": env_int(source, "APP_OLLAMA_RETRIES", 2),
        "llm_max_input_chars": env_int(source, "APP_LLM_MAX_INPUT_CHARS", 40000),
        "confidence_review_threshold": env_float(source, "APP_CONFIDENCE_REVIEW_THRESHOLD", 0.6),
        "format_min_samples": env_int(source, "APP_FORMAT_MIN_SAMPLES", 2),
        "format_min_exam_samples": env_int(source, "APP_FORMAT_MIN_EXAM_SAMPLES", 3),
        "format_score_threshold": env_float(source, "APP_FORMAT_SCORE_THRESHOLD", 0.4),
        "format_max_score": env_float(source, "APP_FORMAT_MAX_SCORE", 0.5),
        "format_verified_weight": env_float(source, "APP_FORMAT_VERIFIED_WEIGHT", 2.0),
        "paperless_url": source.get("APP_PAPERLESS_URL", "http://paperless:8000"),
        "paperless_ui_url": source.get("APP_PAPERLESS_UI_URL", ""),
        "paperless_token": source.get("APP_PAPERLESS_TOKEN", ""),
        "paperless_other_tag": source.get("APP_PAPERLESS_OTHER_TAG", "Otros"),
        "paperless_timeout_seconds": env_float(source, "APP_PAPERLESS_TIMEOUT_SECONDS", 30.0),
        "paperless_poll_interval_seconds": env_float(
            source, "APP_PAPERLESS_POLL_INTERVAL_SECONDS", 1.0
        ),
        "paperless_poll_timeout_seconds": env_float(
            source, "APP_PAPERLESS_POLL_TIMEOUT_SECONDS", 60.0
        ),
        "internal_api_token": source.get("APP_INTERNAL_API_TOKEN", ""),
        "n8n_processing_webhook_url": source.get("APP_N8N_PROCESSING_WEBHOOK_URL", ""),
        "n8n_report_webhook_url": source.get("APP_N8N_REPORT_WEBHOOK_URL", ""),
        "n8n_webhook_token": source.get("APP_N8N_WEBHOOK_TOKEN", ""),
        "media_root": source.get("APP_MEDIA_ROOT", str(BASE_DIR / "var" / "media")),
        "report_output_dir": source.get("APP_REPORT_OUTPUT_DIR", str(BASE_DIR / "var" / "reports")),
        "inbox_dir": source.get("APP_INBOX_DIR", str(BASE_DIR / "var" / "inbox")),
        "inbox_poll_seconds": env_float(source, "APP_INBOX_POLL_SECONDS", 10.0),
        "inbox_settle_seconds": env_float(source, "APP_INBOX_SETTLE_SECONDS", 2.0),
        "inbox_recursive": env_bool(source, "APP_INBOX_RECURSIVE", True),
        "inbox_max_attempts": env_int(source, "APP_INBOX_MAX_ATTEMPTS", 3),
        "inbox_extra_dirs": env_list(source, "APP_INBOX_EXTRA_DIRS"),
        "inbox_exclude_names": env_list(source, "APP_INBOX_EXCLUDE_NAMES", "processed,failed"),
        "allowed_networks": env_list(source, "APP_ALLOWED_NETWORKS"),
        "trusted_proxies": env_list(source, "APP_TRUSTED_PROXIES", "127.0.0.1,::1"),
        "paperless_sync_seconds": env_float(source, "APP_PAPERLESS_SYNC_SECONDS", 60.0),
        "sync_overlap_seconds": env_float(source, "APP_SYNC_OVERLAP_SECONDS", 600.0),
        "cache_dir": source.get("APP_CACHE_DIR", str(BASE_DIR / "var" / "cache")),
        "paperless_webhook_target": source.get("APP_PAPERLESS_WEBHOOK_TARGET", ""),
        "paperless_retries": env_int(source, "APP_PAPERLESS_RETRIES", 2),
        "paperless_retry_backoff_seconds": env_float(
            source, "APP_PAPERLESS_RETRY_BACKOFF_SECONDS", 0.5
        ),
        "n8n_webhook_timeout_seconds": env_float(source, "APP_N8N_WEBHOOK_TIMEOUT_SECONDS", 10.0),
        # Issuer-profile learning: pre-detection, profile-guided extraction,
        # veracity scoring, and review-UI changes are independently flaggable.
        "pre_detection_enabled": env_bool(source, "APP_PRE_DETECTION_ENABLED", True),
        "pre_detection_confidence": env_float(source, "APP_PRE_DETECTION_CONFIDENCE", 0.6),
        "pre_detection_margin": env_float(source, "APP_PRE_DETECTION_MARGIN", 0.15),
        "pre_detection_classifier_enabled": env_bool(
            source, "APP_PRE_DETECTION_CLASSIFIER_ENABLED", False
        ),
        "profile_guided_extraction_enabled": env_bool(
            source, "APP_PROFILE_GUIDED_EXTRACTION_ENABLED", True
        ),
        "profile_context_max_chars": env_int(source, "APP_PROFILE_CONTEXT_MAX_CHARS", 4000),
        "extraction_fallback_model": source.get("APP_EXTRACTION_FALLBACK_MODEL", ""),
        # Pipeline provenance version written into each extraction; recompute
        # treats stored extractions at or above this as fresh enough to clear
        # the stale_extraction marker.
        "approved_pipeline_version": env_float(source, "APP_APPROVED_PIPELINE_VERSION", 1.0),
        # Version stamped into each new extraction's provenance; bump when
        # parsing/classification semantics change so stale extractions are
        # detectable.
        "pipeline_version": env_float(source, "APP_PIPELINE_VERSION", 2.0),
        "veracity_enabled": env_bool(source, "APP_VERACITY_ENABLED", True),
        "review_ui_enabled": env_bool(source, "APP_REVIEW_UI_ENABLED", True),
        "alias_corroboration_min": env_int(source, "APP_ALIAS_CORROBORATION_MIN", 2),
        "profile_quality_floor": env_float(source, "APP_PROFILE_QUALITY_FLOOR", 0.5),
        "profile_drift_threshold": env_float(source, "APP_PROFILE_DRIFT_THRESHOLD", 0.3),
        "eval_regression_tolerance": env_float(source, "APP_EVAL_REGRESSION_TOLERANCE", 0.02),
        "code_revision": source.get("APP_CODE_REVISION", ""),
        "qr_decode_enabled": env_bool(source, "APP_QR_DECODE_ENABLED", False),
        "recovery_interval_seconds": env_float(source, "APP_RECOVERY_INTERVAL_SECONDS", 60.0),
        "recovery_stale_seconds": env_float(source, "APP_RECOVERY_STALE_SECONDS", 1800.0),
        "recovery_max_attempts": env_int(source, "APP_RECOVERY_MAX_ATTEMPTS", 3),
        "recovery_max_queue_wait_seconds": env_float(
            source, "APP_RECOVERY_MAX_QUEUE_WAIT_SECONDS", 21600.0
        ),
        "pipeline_stage_lease_seconds": env_float(
            source, "APP_PIPELINE_STAGE_LEASE_SECONDS", 900.0
        ),
        "email_backend": source.get(
            "APP_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
        ),
        "email_host": source.get("APP_EMAIL_HOST", ""),
        "email_port": env_int(source, "APP_EMAIL_PORT", 587),
        "email_host_user": source.get("APP_EMAIL_HOST_USER", ""),
        "email_host_password": source.get("APP_EMAIL_HOST_PASSWORD", ""),
        "email_use_tls": env_bool(source, "APP_EMAIL_USE_TLS", True),
        "default_from_email": source.get("APP_DEFAULT_FROM_EMAIL", "webmaster@localhost"),
    }


class AppSettings(dict):
    """``APP`` dict that honors runtime overrides stored in the cache.

    Program settings saved through the admin panel are mirrored into the
    shared cache under ``appcfg:v1:<key>``; reads check the cache first so
    every worker sees the new value without a restart. The database table
    ``core.ProgramSetting`` is the durable source of truth and is repopulated
    into the cache on startup.
    """

    _MISSING = object()
    _primed = False

    @staticmethod
    def _cache_key(key: str) -> str:
        return f"appcfg:v1:{key}"

    @classmethod
    def _prime_once(cls) -> None:
        """Load stored overrides into the shared cache, once per process."""
        if cls._primed:
            return
        cls._primed = True
        try:
            from core.settings_admin import prime_cache

            prime_cache()
        except Exception:  # noqa: BLE001 - table may not exist yet / DB down
            pass

    def _override(self, key: str):
        self._prime_once()
        try:
            from django.core.cache import cache

            return cache.get(self._cache_key(key), self._MISSING)
        except Exception:  # noqa: BLE001 - settings must never break startup/reads
            return self._MISSING

    def __getitem__(self, key):
        override = self._override(key)
        if override is not self._MISSING:
            return override
        return super().__getitem__(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


APP = AppSettings(read_app_settings())

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = env_bool(os.environ, "DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list(os.environ, "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
CSRF_TRUSTED_ORIGINS = env_list(os.environ, "DJANGO_CSRF_TRUSTED_ORIGINS", "")
if not CSRF_TRUSTED_ORIGINS:
    # Fallback: trust http(s) origins built from ALLOWED_HOSTS on APP_PORT so
    # fresh deployments without an explicit DJANGO_CSRF_TRUSTED_ORIGINS still
    # accept browser POSTs (login, forms) on the published port.
    _csrf_port = os.environ.get("APP_PORT", "8000")
    CSRF_TRUSTED_ORIGINS = [
        f"{scheme}://{host}:{_csrf_port}"
        for host in ALLOWED_HOSTS
        if host not in ("*", "")
        for scheme in ("http", "https")
    ]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "accounts",
    "catalog",
    "documents",
    "reports",
]

MIDDLEWARE = [
    "core.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.RequestSizeLimitMiddleware",
    "core.middleware.AllowedNetworksMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.permissions",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DB_ENGINE = os.environ.get("DB_ENGINE", "postgres")
if DB_ENGINE == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("DB_NAME", str(BASE_DIR / "var" / "db.sqlite3")),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "paperless_certs"),
            "USER": os.environ.get("DB_USER", "paperless"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "db"),
            "PORT": os.environ.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

EMAIL_BACKEND = APP["email_backend"]
EMAIL_HOST = APP["email_host"]
EMAIL_PORT = APP["email_port"]
EMAIL_HOST_USER = APP["email_host_user"]
EMAIL_HOST_PASSWORD = APP["email_host_password"]
EMAIL_USE_TLS = APP["email_use_tls"]
DEFAULT_FROM_EMAIL = APP["default_from_email"]
PASSWORD_RESET_TIMEOUT = 3600

LANGUAGE_CODE = "es"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_ROOT = APP["media_root"]
MEDIA_URL = "media/"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": APP["cache_dir"],
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

APP_SCHEME = os.environ.get("APP_SCHEME", "http").strip().lower()
if APP_SCHEME not in {"http", "https"}:
    APP_SCHEME = "http"
_SCHEME_HTTPS = APP_SCHEME == "https"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env_bool(os.environ, "DJANGO_SECURE_COOKIES", _SCHEME_HTTPS)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_SSL_REDIRECT = env_bool(os.environ, "DJANGO_SECURE_SSL_REDIRECT", _SCHEME_HTTPS)
SECURE_HSTS_SECONDS = env_int(
    os.environ, "DJANGO_SECURE_HSTS_SECONDS", 31536000 if _SCHEME_HTTPS else 0
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool(
    os.environ, "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", _SCHEME_HTTPS
)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "SAMEORIGIN"

# Reject oversized non-file request bodies early. File size limits are enforced in intake.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

LOG_FORMAT = os.environ.get("LOG_FORMAT", "keyvalue")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {
            "()": (
                "core.logging.JsonFormatter"
                if LOG_FORMAT == "json"
                else "core.logging.KeyValueFormatter"
            ),
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "filters": {
        "request_id": {"()": "core.logging.RequestIdFilter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}
