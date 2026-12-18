"""
Django settings for config project.

Configured for Docker Compose with PostgreSQL, Redis, and Celery.
"""

import environ
from pathlib import Path
from datetime import timedelta


# ---------------------------------------------------------------------
# Base directory and environment variables
# ---------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)

environ.Env.read_env(BASE_DIR / ".env")


# ---------------------------------------------------------------------
# Security settings
# ---------------------------------------------------------------------

SECRET_KEY = env("SECRET_KEY")
SMS_IR_API_KEY = env("SMS_IR_API_KEY", default="")

DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = ["*"]

FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")
BACKEND_URL = env("BACKEND_URL", default="http://localhost:8000")

CORS_ALLOWED_ORIGINS = [
    FRONTEND_URL,
]
# ---------------------------------------------------------------------
# Application definition
# ---------------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "boards.apps.BoardsConfig",
    "accounts",
    "burndown",
    "retrospectives",
    "core",
    "captcha",
    "corsheaders",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "core.middleware.request_logging_middleware",
    "django.middleware.security.SecurityMiddleware",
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
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# ---------------------------------------------------------------------
# Database: PostgreSQL
# ---------------------------------------------------------------------

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default=f"postgres://{env('POSTGRES_USER', default='backend_user')}:"
        f"{env('POSTGRES_PASSWORD', default='local_password')}@"
        f"{env('POSTGRES_HOST', default='db')}:"
        f"{env('POSTGRES_PORT', default='5432')}/"
        f"{env('POSTGRES_DB', default='backend_db')}",
    ),
}


# ---------------------------------------------------------------------
# Custom user model
# ---------------------------------------------------------------------

AUTH_USER_MODEL = "accounts.User"


# ---------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.MinimumLengthValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.NumericPasswordValidator"
        ),
    },
]


# ---------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# ---------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------

STATIC_URL = "static/"

STATIC_ROOT = BASE_DIR / "staticfiles"


# ---------------------------------------------------------------------
# Media files
# ---------------------------------------------------------------------

MEDIA_URL = "/media/"

MEDIA_ROOT = BASE_DIR / "media"


# ---------------------------------------------------------------------
# Email configuration
# ---------------------------------------------------------------------

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Public frontend origin used when returning copyable board invite links.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")


# ---------------------------------------------------------------------
# Celery configuration
# ---------------------------------------------------------------------

# Burndown display cache uses a bounded Redis service so cache eviction cannot
# affect the Celery broker or result backend.
BURNDOWN_CACHE_ENABLED = env.bool("BURNDOWN_CACHE_ENABLED", default=True)
BURNDOWN_CACHE_TTL_SECONDS = env.int("BURNDOWN_CACHE_TTL_SECONDS", default=30)
BURNDOWN_CACHE_MAX_ENTRY_BYTES = env.int(
    "BURNDOWN_CACHE_MAX_ENTRY_BYTES", default=131072
)

CACHES = {
    # Preserve Django's normal local-memory default; burndown opts in
    # explicitly to the separate Redis alias below.
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "karboard-default-cache",
    },
    "burndown": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env(
            "BURNDOWN_CACHE_URL",
            default="redis://redis-cache:6379/0",
        ),
        "KEY_PREFIX": "karboard",
        "TIMEOUT": BURNDOWN_CACHE_TTL_SECONDS,
        "OPTIONS": {
            "serializer": "core.cache_helper.JSONSerializer",
            "socket_connect_timeout": 0.25,
            "socket_timeout": 0.25,
            "max_connections": 20,
        },
    },
}

CELERY_BROKER_URL = env(
    "CELERY_BROKER_URL",
    default="redis://redis:6379/0",
)

CELERY_RESULT_BACKEND = env(
    "CELERY_RESULT_BACKEND",
    default="redis://redis:6379/1",
)

CELERY_ACCEPT_CONTENT = ["json"]

CELERY_TASK_SERIALIZER = "json"

CELERY_RESULT_SERIALIZER = "json"

CELERY_TIMEZONE = TIME_ZONE

CELERY_ENABLE_UTC = True

CELERY_TASK_TRACK_STARTED = True

CELERY_BEAT_SCHEDULE = {
    "advance-board-sprints-every-minute": {
        "task": "boards.tasks.advance_expired_board_sprints",
        "schedule": 60.0,
    },
    "send-due-card-reminders-every-minute": {
        "task": "boards.tasks.send_due_card_reminders",
        "schedule": 60.0,
    },
    "purge-expired-notifications-daily": {
        "task": "boards.tasks.purge_expired_notifications",
        "schedule": 86400.0,
    },
}


# ---------------------------------------------------------------------
# Default primary key field type
# ---------------------------------------------------------------------

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.authentication.LoggingJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}


# ---------------------------------------------------------------------
# JWT authentication
# ---------------------------------------------------------------------

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
}

# ---------------------------------------------------------------------
# JWT Refresh Cookie Configuration
# ---------------------------------------------------------------------

JWT_REFRESH_COOKIE_NAME = "refresh"

JWT_COOKIE_SECURE = not DEBUG

JWT_COOKIE_SAMESITE = "Lax"

JWT_REFRESH_COOKIE_PATH = "/api/accounts/"

JWT_REFRESH_COOKIE_MAX_AGE = 7 * 24 * 60 * 60
# ---------------------------------------------------------------------
# API documentation: Swagger / OpenAPI
# ---------------------------------------------------------------------

SPECTACULAR_SETTINGS = {
    "TITLE": "KarBoard API",
    "DESCRIPTION": "Interactive API documentation for the KarBoard backend.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_SETTINGS": {
        "deepLinking": True,
        "persistAuthorization": True,
    },
}


# ---------------------------------------------------------------------
# CAPTCHA configuration
# ---------------------------------------------------------------------

CAPTCHA_LENGTH = 5

CAPTCHA_TIMEOUT = 5

OTP_EXPIRY_MINUTES = 5
OTP_MAX_ATTEMPTS = 5

CAPTCHA_FONT_SIZE = 30

CAPTCHA_IMAGE_SIZE = (180, 60)

CAPTCHA_BACKGROUND_COLOR = "#F8F3EF"

CAPTCHA_FOREGROUND_COLOR = "#302A35"

CAPTCHA_LETTER_ROTATION = (-25, 25)

CAPTCHA_NOISE_FUNCTIONS = (
    "captcha.helpers.noise_arcs",
    "captcha.helpers.noise_dots",
)

CAPTCHA_FILTER_FUNCTIONS = ("captcha.helpers.post_smooth",)

CAPTCHA_TEST_MODE = False

# ---------------------------------------------------------------------
# CAPTCHA provider configuration
# ---------------------------------------------------------------------

# Active provider: "local" (django-simple-captcha) or "turnstile" (Cloudflare).
CAPTCHA_PROVIDER = env("CAPTCHA_PROVIDER", default="local")

TURNSTILE_SITE_KEY = env("TURNSTILE_SITE_KEY", default="")
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")
TURNSTILE_VERIFY_URL = env(
    "TURNSTILE_VERIFY_URL",
    default="https://challenges.cloudflare.com/turnstile/v0/siteverify",
)
TURNSTILE_TIMEOUT_SECONDS = env.float("TURNSTILE_TIMEOUT_SECONDS", default=5.0)

# When the external provider is unreachable, fall back to the local captcha.
CAPTCHA_FALLBACK_TO_LOCAL = env.bool("CAPTCHA_FALLBACK_TO_LOCAL", default=True)

# How long the circuit breaker keeps routing new challenges to the local captcha
# after the external provider reports an outage.
CAPTCHA_PROVIDER_OUTAGE_SECONDS = env.int(
    "CAPTCHA_PROVIDER_OUTAGE_SECONDS", default=60
)

# ---------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------


# ---------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,

    "filters": {
        "request_context": {
            "()": "core.logging.RequestContextFilter",
        },
    },

    "formatters": {
        "standard": {"()": "core.logging.JSONFormatter"},
    },

    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "standard",
            "filters": ["request_context"],
        },
    },

    "root": {
        "handlers": ["console"],
        "level": env("DJANGO_LOG_LEVEL", default="INFO").upper(),
    },
    "loggers": {
        "django": {"handlers": [], "propagate": True},
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}


# ---------------------------------------------------------------------
# AI configuration
# ---------------------------------------------------------------------

AI_API_KEY = env("AI_API_KEY", default="")

AI_API_BASE_URL = env(
    "AI_API_BASE_URL",
    default="https://1xai.ir/v1",
)

AI_EMBEDDING_MODEL = env(
    "AI_EMBEDDING_MODEL",
    default="text-embedding-3-small",
)

AI_EMBEDDING_DIMENSIONS = 1536
