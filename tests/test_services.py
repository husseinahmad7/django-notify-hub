"""
Tests for NotificationService and NotificationHub (facade).
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model

from django_notify_hub.backends.dummy import DummyBackend
from django_notify_hub.backends.factory import BackendFactory
from django_notify_hub.hub import NotificationHub
from django_notify_hub.models import Notification, NotificationTemplate
from django_notify_hub.repositories import NotificationRepository
from django_notify_hub.services.notification import NotificationService
from django_notify_hub.types import NotificationChannel, NotificationPayload, NotificationPriority, NotificationStatus

User = get_user_model()


@pytest.fixture
def sync_settings(settings):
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
    return settings


@pytest.fixture
def dummy_payload():
    return NotificationPayload(
        title={"en": "Service Test"},
        body={"en": "Testing service layer."},
        priority=NotificationPriority.NORMAL,
        channels=(NotificationChannel.DUMMY,),
    )


@pytest.mark.django_db
class TestNotificationServiceSync:
    def test_send_creates_db_record(self, sync_settings, user, dummy_payload):
        service = NotificationService()
        service.send(dummy_payload, user)
        assert Notification.objects.filter(to_user=user).count() == 1

    def test_send_updates_status_to_sent(self, sync_settings, user, dummy_payload):
        service = NotificationService()
        service.send(dummy_payload, user)
        n = Notification.objects.get(to_user=user)
        assert n.status == NotificationStatus.SENT.value

    def test_send_many_creates_one_record_per_user(self, sync_settings, user, user2, dummy_payload):
        service = NotificationService()
        service.send_many(dummy_payload, [user, user2])
        notifications = list(Notification.objects.order_by("pk"))
        assert len(notifications) == 2
        assert NotificationTemplate.objects.count() == 1
        assert notifications[0].template_id == notifications[1].template_id

    def test_send_many_empty_recipients_no_op(self, sync_settings, dummy_payload):
        service = NotificationService()
        service.send_many(dummy_payload, [])
        assert Notification.objects.count() == 0

    def test_send_backend_failure_sets_failed_status(self, sync_settings, user, dummy_payload):
        service = NotificationService()
        with patch.object(DummyBackend, "_deliver", side_effect=Exception("Backend error")):
            service.send(dummy_payload, user)
        n = Notification.objects.get(to_user=user)
        assert n.status == NotificationStatus.FAILED.value

    def test_mark_read_delegates_to_repository(self, sync_settings, user, notification):
        service = NotificationService()
        result = service.mark_read(notification.pk, user)
        assert result is True
        notification.refresh_from_db()
        assert notification.is_read is True

    def test_mark_many_read_delegates_to_repository(self, sync_settings, user, notification):
        service = NotificationService()
        count = service.mark_many_read([notification.pk], user)
        assert count == 1


@pytest.mark.django_db
class TestNotificationServiceAsync:
    def test_send_dispatches_to_celery(self, settings, user, dummy_payload):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
            "ASYNC": True,
            "CELERY_QUEUE": "notifications",
        }
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        mock_task = MagicMock()
        mock_task.apply_async = MagicMock()

        service = NotificationService()
        with patch("django_notify_hub.services.notification.NotificationService._dispatch_async") as mock_dispatch:
            service.send(dummy_payload, user)
            mock_dispatch.assert_called_once_with(dummy_payload, user)

    def test_async_falls_back_to_sync_without_celery(self, settings, user, dummy_payload):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
            "ASYNC": True,
            "CELERY_QUEUE": "notifications",
        }
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        service = NotificationService()
        # Simulate Celery not being installed: make the tasks import raise ImportError.
        # _dispatch_async catches that ImportError and falls back to _send_sync.
        with patch.object(service, "_send_sync") as mock_sync:
            with patch.dict("sys.modules", {"django_notify_hub.tasks": None}):
                service.send(dummy_payload, user)
        mock_sync.assert_called_once_with(dummy_payload, user)


@pytest.mark.django_db
class TestNotificationHub:
    def test_hub_send_creates_record(self, sync_settings, user):
        hub = NotificationHub()
        hub.send(
            title={"en": "Hub Test"},
            body={"en": "From the hub."},
            recipient=user,
        )
        # DummyBackend uses channel "dummy"; hub defaults to FCM but dummy is registered
        assert Notification.objects.filter(to_user=user).count() == 1

    def test_hub_send_many(self, sync_settings, user, user2):
        hub = NotificationHub()
        hub.send_many(
            title={"en": "Broadcast"},
            body={"en": "To many."},
            recipients=[user, user2],
        )
        assert Notification.objects.count() == 2

    def test_hub_send_with_callable_title(self, sync_settings, user):
        hub = NotificationHub()
        hub.send(
            title=lambda obj: {"en": f"Hi {getattr(obj, 'username', 'user')}"},
            body={"en": "Callable title test."},
            recipient=user,
            related_object=user,
        )
        n = Notification.objects.get(to_user=user)
        assert n.title == {"en": f"Hi {user.username}"}
        assert n.template is None

    def test_hub_send_with_callable_body_and_data(self, sync_settings, user):
        hub = NotificationHub()
        hub.send(
            title={"en": "Callable payload"},
            body=lambda obj: {"en": f"Body for {obj.username}"},
            data=lambda obj: {"username": obj.username, "object_id": str(obj.pk)},
            recipient=user,
            related_object=user,
            channels=(NotificationChannel.DUMMY,),
        )
        notification = Notification.objects.get(to_user=user)
        assert notification.override_body == {"en": f"Body for {user.username}"}
        assert notification.custom_data == {"username": user.username, "object_id": str(user.pk)}
        assert notification.template is None

    def test_hub_send_many_with_callable_template_uses_shared_template(self, sync_settings, user, user2):
        hub = NotificationHub()
        user2.preferred_language = "ar"
        event = SimpleNamespace(code="SYS-42")

        hub.send_many(
            title=lambda obj: {"en": f"Alert {obj.code}", "ar": f"تنبيه {obj.code}"},
            body=lambda obj: {"en": f"Event {obj.code}", "ar": f"حدث {obj.code}"},
            data=lambda obj: {"code": obj.code},
            recipients=[user, user2],
            related_object=event,
            channels=(NotificationChannel.DUMMY,),
        )

        notifications = list(Notification.objects.select_related("template").order_by("to_user_id"))
        assert len(notifications) == 2
        assert NotificationTemplate.objects.count() == 1
        assert notifications[0].template_id == notifications[1].template_id

        by_user_id = {notification.to_user_id: notification for notification in notifications}
        assert by_user_id[user.pk].lang == "en"
        assert by_user_id[user.pk].get_title() == "Alert SYS-42"
        assert by_user_id[user2.pk].lang == "ar"
        assert by_user_id[user2.pk].get_title() == "تنبيه SYS-42"
        assert notifications[0].template.data == {"code": "SYS-42"}

