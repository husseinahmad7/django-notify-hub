"""
Tests for backend implementations:
  - AbstractNotificationBackend contract
  - DummyBackend in-memory behaviour
  - EmailBackend with mocked send_mail
  - BackendFactory registry & loading
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from django_notify_hub.backends.dummy import DummyBackend
from django_notify_hub.backends.email import EmailBackend
from django_notify_hub.backends.factory import BackendFactory
from django_notify_hub.backends.websocket import WebSocketBackend
from django_notify_hub.exceptions import BackendNotConfiguredError
from django_notify_hub.types import NotificationChannel, NotificationPayload, NotificationPriority


@pytest.fixture
def payload():
    return NotificationPayload(
        title={"en": "Hello!", "ar": "أهلاً!"},
        body={"en": "You have a message.", "ar": "لديك رسالة."},
        priority=NotificationPriority.NORMAL,
        channels=(NotificationChannel.DUMMY,),
    )


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.pk = 1
    user.email = "test@example.com"
    return user


# ── DummyBackend ──────────────────────────────────────────────────────────────

class TestDummyBackend:
    def test_send_records_entry(self, payload, mock_user):
        backend = DummyBackend()
        backend.send(payload, mock_user)
        assert len(backend.sent) == 1
        assert backend.sent[0]["recipient"] == mock_user

    def test_send_many_records_all(self, payload):
        backend = DummyBackend()
        users = [MagicMock(pk=i) for i in range(3)]
        backend.send_many(payload, users)
        assert len(backend.sent) == 3

    def test_reset_clears_sent(self, payload, mock_user):
        backend = DummyBackend()
        backend.send(payload, mock_user)
        backend.reset()
        assert backend.sent == []

    def test_channel_is_dummy(self):
        assert DummyBackend.channel == NotificationChannel.DUMMY

    def test_payload_stored_correctly(self, payload, mock_user):
        backend = DummyBackend()
        backend.send(payload, mock_user)
        entry = backend.sent[0]
        assert entry["payload"] is payload
        assert entry["payload"].get_title("en") == "Hello!"


# ── EmailBackend ──────────────────────────────────────────────────────────────

class TestEmailBackend:
    def test_channel_is_email(self):
        assert EmailBackend.channel == NotificationChannel.EMAIL

    def test_send_calls_send_mail(self, settings, payload, mock_user):
        settings.DJANGO_NOTIFY = {"EMAIL_FROM": "noreply@example.com", "EMAIL_LANG": "en"}
        mock_user.email = "user@example.com"

        with patch("django_notify_hub.backends.email.send_mail") as mock_send:
            backend = EmailBackend()
            backend.send(payload, mock_user)
            mock_send.assert_called_once()
            call_kwargs = mock_send.call_args
            assert "Hello!" in str(call_kwargs)

    def test_send_skips_user_without_email(self, settings, payload):
        settings.DJANGO_NOTIFY = {"EMAIL_FROM": "noreply@example.com", "EMAIL_LANG": "en"}
        user_no_email = MagicMock(spec=[])
        user_no_email.pk = 99
        # user_no_email has no email attribute

        with patch("django_notify_hub.backends.email.send_mail") as mock_send:
            backend = EmailBackend()
            backend.send(payload, user_no_email)
            mock_send.assert_not_called()


def custom_group_resolver(recipient, payload):
    return [f"tenant.alpha", f"notify.user.{recipient.pk}"]


class TestWebSocketBackend:
    def test_channel_is_websocket(self):
        assert WebSocketBackend.channel == NotificationChannel.WEBSOCKET

    def test_send_uses_default_user_group(self, settings, payload, mock_user):
        settings.DJANGO_NOTIFY = {
            "WEBSOCKET_USER_GROUP_TEMPLATE": "notify.user.{user_id}",
        }
        sender = MagicMock()
        layer = MagicMock()
        with patch.object(WebSocketBackend, "_load_channel_layer", return_value=layer):
            with patch("django_notify_hub.backends.websocket.async_to_sync", return_value=sender):
                backend = WebSocketBackend()
                backend.send(payload, mock_user)
        sender.assert_called_once()
        args = sender.call_args.args
        assert args[0] == "notify.user.1"
        assert args[1]["type"] == "notify.message"
        assert args[1]["notification"]["channel"] == "websocket"
        assert args[1]["notification"]["recipient_id"] == 1
        assert args[1]["notification"]["recipient_ids"] == [1]

    def test_send_many_deduplicates_groups(self, settings, payload):
        settings.DJANGO_NOTIFY = {
            "WEBSOCKET_GROUP_RESOLVER": custom_group_resolver,
        }
        users = [MagicMock(pk=1), MagicMock(pk=2)]
        sender = MagicMock()
        layer = MagicMock()
        with patch.object(WebSocketBackend, "_load_channel_layer", return_value=layer):
            with patch("django_notify_hub.backends.websocket.async_to_sync", return_value=sender):
                backend = WebSocketBackend()
                delivered = backend.send_many(payload, users)
        assert delivered == 2
        called_groups = [call.args[0] for call in sender.call_args_list]
        assert called_groups == ["tenant.alpha", "notify.user.1", "notify.user.2"]
        shared_message = sender.call_args_list[0].args[1]
        assert shared_message["notification"]["recipient_ids"] == [1, 2]
        assert "recipient_id" not in shared_message["notification"]

    def test_send_accepts_dotted_path_group_resolver(self, settings, payload, mock_user):
        settings.DJANGO_NOTIFY = {
            "WEBSOCKET_GROUP_RESOLVER": "tests.test_backends.custom_group_resolver",
        }
        sender = MagicMock()
        layer = MagicMock()
        with patch.object(WebSocketBackend, "_load_channel_layer", return_value=layer):
            with patch("django_notify_hub.backends.websocket.async_to_sync", return_value=sender):
                backend = WebSocketBackend()
                backend.send(payload, mock_user)
        called_groups = [call.args[0] for call in sender.call_args_list]
        assert called_groups == ["tenant.alpha", "notify.user.1"]

    def test_setup_raises_clear_error_without_channels(self, settings):
        settings.DJANGO_NOTIFY = {}
        backend = object.__new__(WebSocketBackend)
        with patch(
            "django_notify_hub.backends.websocket.importlib.import_module",
            side_effect=ImportError,
        ):
            with pytest.raises(ImportError, match="Django Channels"):
                backend._load_channel_layer()


# ── BackendFactory ────────────────────────────────────────────────────────────

class TestBackendFactory:
    def test_get_dummy_backend(self, settings):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        }
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        backend = BackendFactory.get("dummy")
        assert isinstance(backend, DummyBackend)

    def test_get_unknown_channel_raises(self, settings):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        }
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        with pytest.raises(BackendNotConfiguredError):
            BackendFactory.get("nonexistent")

    def test_all_returns_list(self, settings):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        }
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        backends = BackendFactory.all()
        assert len(backends) == 1
        assert isinstance(backends[0], DummyBackend)

    def test_reset_clears_registry(self, settings):
        settings.DJANGO_NOTIFY = {
            "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        }
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        BackendFactory.get("dummy")   # populate
        BackendFactory.reset()

        # After reset, factory should re-initialize on next access
        from django_notify_hub.backends.factory import _initialized
        assert _initialized is False

    def test_invalid_dotted_path_logs_error(self, settings):
        settings.DJANGO_NOTIFY = {"BACKENDS": ["invalid.path.DoesNotExist"]}
        BackendFactory.reset()
        from django_notify_hub.conf import app_settings
        app_settings.reload()

        # Factory should handle the error gracefully (not crash) and return empty
        backends = BackendFactory.all()
        assert backends == []

