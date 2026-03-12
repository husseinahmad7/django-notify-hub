"""
Shared pytest fixtures for django-notify-hub tests.
"""
from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model

from django_notify_hub.backends.dummy import DummyBackend
from django_notify_hub.backends.factory import BackendFactory
from django_notify_hub.models import Notification, NotificationTemplate
from django_notify_hub.types import NotificationChannel, NotificationPayload, NotificationPriority

User = get_user_model()


# ── User fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="alice",
        email="alice@example.com",
        password="password123",
    )


@pytest.fixture
def user2(db):
    return User.objects.create_user(
        username="bob",
        email="bob@example.com",
        password="password123",
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        username="admin",
        email="admin@example.com",
        password="adminpass",
    )


# ── Backend fixtures ──────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_backend_factory():
    """
    Reset BackendFactory before/after each test so settings overrides take effect.
    Also resets the DummyBackend's sent log.
    """
    BackendFactory.reset()
    yield
    BackendFactory.reset()


@pytest.fixture
def dummy_backend(settings):
    """
    Ensure DummyBackend is the active backend for the current test.
    Returns the DummyBackend instance from the factory.
    """
    settings.DJANGO_NOTIFY = {
        "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        "DEFAULT_CHANNELS": ["dummy"],
        "ASYNC": False,
        "CELERY_MAX_RETRIES": 3,
        "CELERY_RETRY_BACKOFF": 1,
    }
    BackendFactory.reset()
    from django_notify_hub.conf import app_settings
    app_settings.reload()
    backend = BackendFactory.get("dummy")
    yield backend
    backend.reset()


# ── Payload fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def en_payload():
    return NotificationPayload(
        title={"en": "Hello!", "ar": "أهلاً!"},
        body={"en": "You have a new message.", "ar": "لديك رسالة جديدة."},
        data={"object_id": "42", "model_name": "Message"},
        priority=NotificationPriority.NORMAL,
        channels=(NotificationChannel.DUMMY,),
    )


# ── Notification model fixtures ───────────────────────────────────────────────

@pytest.fixture
def notification(db, user):
    template = NotificationTemplate.objects.create(
        title={"en": "Test Notification", "ar": "إشعار تجريبي"},
        body={"en": "This is a test.", "ar": "هذا اختبار."},
        data={"object_id": "1"},
        priority="normal",
        channel="dummy",
    )
    return Notification.objects.create(to_user=user, template=template, lang="en", status="pending")


@pytest.fixture
def read_notification(db, user):
    return Notification.objects.create(
        to_user=user,
        lang="en",
        override_title={"en": "Read Notification"},
        override_body={"en": "Already read."},
        custom_data={},
        custom_priority="normal",
        custom_channel="dummy",
        status="read",
        is_read=True,
    )

