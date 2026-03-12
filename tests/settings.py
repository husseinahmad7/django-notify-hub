"""
Minimal Django settings for the django-notify-hub test suite.

All tests use DummyBackend (no real FCM or email calls) and run
synchronously (ASYNC=False) for simplicity.
"""
SECRET_KEY = "django-notify-hub-test-secret-key"
ROOT_URLCONF = "tests.urls"

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django_notify_hub",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Use DummyBackend so no real FCM / email calls are made during tests.
DJANGO_NOTIFY = {
    "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
    "DEFAULT_CHANNELS": ["dummy"],
    "ASYNC": False,
    "CELERY_MAX_RETRIES": 3,
    "CELERY_RETRY_BACKOFF": 1,
    "PAGINATION_PAGE_SIZE": 10,
    "PAGINATION_MAX_PAGE_SIZE": 50,
}

# Silence unnecessary middleware warnings
USE_TZ = True
TIME_ZONE = "UTC"

# Email backend for EmailBackend tests
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
EMAIL_FROM = "noreply@example.com"

