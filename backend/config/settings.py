from pathlib import Path
from datetime import timedelta
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-change-this-in-production")

DEBUG = os.environ.get("DEBUG", "True").lower() in ("1", "true", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("ALLOWED_HOSTS", "*").split(",")
    if h.strip()
]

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
    "corsheaders",
    "users",
    "ai_engine",
    "strategy_engine",
    "market_data",
    "paper_trading",
    "broker_accounts",
    "backtesting",
    "deploy",
    "brokers",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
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
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "users.User"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ── CORS — local dev + configurable production origins (e.g. Vercel) ───────────
_extra_cors_origins = [
    o.strip().rstrip("/")
    for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]
CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    *_extra_cors_origins,
]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_ALL_ORIGINS = os.environ.get("CORS_ALLOW_ALL_ORIGINS", "True").lower() in ("1", "true", "yes")
if _extra_cors_origins:
    CSRF_TRUSTED_ORIGINS = _extra_cors_origins

AI_PROVIDER = os.environ.get(
    "AI_PROVIDER",
    "gemini"
)

GOOGLE_API_KEY = os.environ.get(
    "GOOGLE_API_KEY",
    ""
)

GOOGLE_MODEL = os.environ.get(
    "GOOGLE_MODEL",
    "gemini-2.5-flash"
)

OPENROUTER_API_KEY = os.environ.get(
    "OPENROUTER_API_KEY",
    ""
)

OPENROUTER_MODEL = os.environ.get(
    "OPENROUTER_MODEL",
     "openai/gpt-oss-120b:free"
)

BROKER_ENCRYPTION_KEY = os.environ.get(
    "BROKER_ENCRYPTION_KEY",
    "u0jK8mWQh9Yf4M8jv7rD3wB5kL1nX6aZc2VgH0pQeRs="
).encode("utf-8")

print("=" * 50)
print("AI_PROVIDER:", AI_PROVIDER)
print("GOOGLE_MODEL:", GOOGLE_MODEL)
print("GOOGLE_API_KEY:", bool(GOOGLE_API_KEY))
print("OPENROUTER_MODEL:", OPENROUTER_MODEL)
print("OPENROUTER_API_KEY:", bool(OPENROUTER_API_KEY))
print("=" * 50)

# Filter out repetitive GET polling logs from server terminal output
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "skip_polling_logs": {
            "()": "django.utils.log.CallbackFilter",
            "callback": lambda record: not any(
                p in record.getMessage()
                for p in ["/api/brokers/positions/", "/api/paper/positions/", "/api/brokers/orders/"]
            ),
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["skip_polling_logs"],
        },
    },
    "loggers": {
        "django.server": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}