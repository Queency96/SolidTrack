
from pathlib import Path
from decouple import config
from datetime import timedelta
import os


# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Security
SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", cast=bool)


# Application definition
INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cloudinary_storage",
    "cloudinary",

    # Third Party Apps
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "django_filters",
    "corsheaders",
    "rest_framework_simplejwt.token_blacklist",

    # Local Apps
    "accounts.apps.AccountsConfig",
    "customers",
    "vendors",
    "riders",
    "deliveries",
    "wallet",
    "tracking",
    "chat",
    "notifications",
    "common",
    "communications",
    "order",
    "cart",
    "checkout",
    "administration.apps.AdministrationConfig",
    "promotions.apps.PromotionsConfig",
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
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# Database
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME"),
        "USER": config("DB_USER"),
        "PASSWORD": config("DB_PASSWORD"),
        "HOST": config("DB_HOST"),
        "PORT": config("DB_PORT"),
    }
}

DATABASES["default"]["CONN_MAX_AGE"] = 0
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DATABASES["default"]["OPTIONS"] = {
    "connect_timeout": 10,
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 5,
}


# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}


# JWT
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}


CORS_ALLOW_ALL_ORIGINS = True


# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# Static and media files
STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


# Cloudinary
CLOUDINARY_URL = config("CLOUDINARY_URL", default="")
os.environ["CLOUDINARY_URL"] = CLOUDINARY_URL # type: ignore


# API documentation
SPECTACULAR_SETTINGS = {
    "TITLE": "SolidTrack API",
    "DESCRIPTION": "Logistics Delivery Backend API",
    "VERSION": "1.0.0",
}


# Custom user model
AUTH_USER_MODEL = "accounts.User"


# Email
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = config("EMAIL_HOST")
EMAIL_PORT = config("EMAIL_PORT", cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", cast=bool)

DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL")
FRONTEND_URL = config("FRONTEND_URL")


# Maps
MAP_PROVIDER = "OPENROUTE"
OPENROUTESERVICE_API_KEY = config("OPENROUTESERVICE_API_KEY")


# Hosts
ALLOWED_HOSTS = config(
    "ALLOWED_HOSTS",
    cast=lambda v: [s.strip() for s in v.split(",")],
)


# WhatsApp
WHATSAPP_PHONE_NUMBER_ID = config("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_ACCESS_TOKEN = config("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_BUSINESS_ACCOUNT_ID = config("WHATSAPP_BUSINESS_ACCOUNT_ID")
WHATSAPP_WEBHOOK_VERIFY_TOKEN = config("WHATSAPP_WEBHOOK_VERIFY_TOKEN")


# GeoIP
GEOIP_PATH = os.path.join(BASE_DIR, "geoip")

IPWARE_META_PRECEDENCE_ORDER = (
    "HTTP_X_FORWARDED_FOR",
    "REMOTE_ADDR",
)


# Paystack webhook IP addresses
PAYSTACK_WEBHOOK_IPS = [
    "52.31.139.75",
    "52.49.173.169",
    "52.214.14.220",
]


# Paystack credentials
PAYSTACK_SECRET_KEY = config("PAYSTACK_SECRET_KEY")
PAYSTACK_PUBLIC_KEY = config("PAYSTACK_PUBLIC_KEY")
PAYSTACK_CALLBACK_URL = config(
    "PAYSTACK_CALLBACK_URL",
    default="https://yourapp.com/payments/callback/",
)


# ==================================================
# Celery
# ==================================================

CELERY_BROKER_URL = config("CELERY_BROKER_URL")

CELERY_RESULT_BACKEND = config(
    "CELERY_RESULT_BACKEND",
    default="",
)

# Serialization
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"

# Time zone
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True

# Task behaviour
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True

# Worker behaviour
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_WORKER_MAX_TASKS_PER_CHILD = 200


# Celery Beat schedule
CELERY_BEAT_SCHEDULE = {

    # Offer lifecycle
    "deliveries.expire_stale_offers": {
        "task": "deliveries.expire_stale_offers",
        "schedule": 60.0,
    },

    # Scheduled dispatch
    "order.dispatch_scheduled_deliveries": {
        "task": "order.dispatch_scheduled_deliveries",
        "schedule": 60.0,
    },

    # OTP safety net
    "order.sweep_missing_delivery_otps": {
        "task": "order.sweep_missing_delivery_otps",
        "schedule": 300.0,
    },

    # Refund retry
    "order.retry_failed_refunds": {
        "task": "order.retry_failed_refunds",
        "schedule": 900.0,
    },

    # Rider earnings settlement
    "wallet.settle_rider_earnings": {
        "task": "wallet.settle_rider_earnings",
        "schedule": 900.0,
    },

    # Email outbox recovery
    # Re-dispatch pending emails and recover stale processing records.
    "accounts.sweep_email_outbox": {
        "task": "accounts.sweep_email_outbox",
        "schedule": 60.0,
    },

    # Housekeeping
    "common.cleanup_ip_state_mappings": {
        "task": "common.cleanup_ip_state_mappings",
        "schedule": 86400.0,
    },

    # Rider withdrawal recovery
    # Verify existing Paystack transfers that remain PROCESSING.
    "riders.reconcile_pending_withdrawals": {
        "task": "riders.reconcile_pending_withdrawals",
        "schedule": 300.0,
    },
}
