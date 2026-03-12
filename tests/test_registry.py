"""
Tests for SignalRegistry — Observer Pattern coverage.

Tests use a real Django model (User) to verify signal wiring without
requiring project-specific models.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model

from django_notify_hub.backends.factory import BackendFactory
from django_notify_hub.exceptions import RecipientFieldError, SignalRegistrationError
from django_notify_hub.models import Notification
from django_notify_hub.services.registry import SignalRegistry, _ModelSignalHandler
from django_notify_hub.types import NotificationChannel, NotificationPayload, NotificationPriority

User = get_user_model()


@pytest.fixture(autouse=True)
def cleanup_signal_registry():
    """Disconnect all signals registered via SignalRegistry after each test.

    Without this, signal handlers created by on_create/on_update persist for
    the entire process lifetime and fire during unrelated tests, creating
    spurious Notification records that break count assertions.
    """
    yield
    SignalRegistry.disconnect_all()


@pytest.fixture(autouse=True)
def sync_dummy_backend(settings):
    settings.DJANGO_NOTIFY = {
        "BACKENDS": ["django_notify_hub.backends.dummy.DummyBackend"],
        "DEFAULT_CHANNELS": ["dummy"],
        "ASYNC": False,
    }
    BackendFactory.reset()
    from django_notify_hub.conf import app_settings
    app_settings.reload()


@pytest.mark.django_db
class TestSignalRegistryOnCreate:
    def test_on_create_sends_notification(self, user):
        """Registering on_create for User should send a notification when a new User is created."""
        mock_service = MagicMock()

        SignalRegistry.on_create(
            app_label="auth", model_name="user",
            title={"en": "New user"},
            body={"en": "A user was created."},
            recipients=user,
            data=None,
        )

        # Patch the service on the handler (tricky — patch at module level)
        with patch("django_notify_hub.services.registry._ModelSignalHandler._notify") as mock_notify:
            new_user = User.objects.create_user(username="triggered", email="t@t.com", password="p")
            assert mock_notify.called

    def test_on_create_invalid_model_raises(self):
        with pytest.raises(SignalRegistrationError):
            SignalRegistry.on_create(
                app_label="nonexistent", model_name="Model",
                title={"en": "t"}, body={"en": "b"}, recipients=None,
            )


@pytest.mark.django_db
class TestSignalRegistryOnUpdate:
    def test_on_update_fires_when_condition_met(self, user):
        """on_update should fire when condition(old, new) is True."""
        with patch("django_notify_hub.services.registry._ModelSignalHandler._notify") as mock_notify:
            SignalRegistry.on_update(
                app_label="auth", model_name="user",
                title={"en": "Updated"},
                body={"en": "Email changed."},
                recipients=user,
                condition=lambda old, new: old.email != new.email,
            )
            user.email = "new@example.com"
            user.save()
            assert mock_notify.called

    def test_on_update_skips_when_condition_not_met(self, user):
        with patch("django_notify_hub.services.registry._ModelSignalHandler._notify") as mock_notify:
            SignalRegistry.on_update(
                app_label="auth", model_name="user",
                title={"en": "Updated"},
                body={"en": "Email changed."},
                recipients=user,
                condition=lambda old, new: old.email != new.email,
            )
            # Save without changing email → condition is False
            user.save()
            assert not mock_notify.called

    def test_on_update_invalid_model_raises(self):
        with pytest.raises(SignalRegistrationError):
            SignalRegistry.on_update(
                app_label="bad_app", model_name="BadModel",
                title={"en": "t"}, body={"en": "b"}, recipients=None,
            )


class TestModelSignalHandler:
    def test_resolve_recipients_string_dotted_path(self, user):
        """A dot-separated string resolves via getattr traversal on the instance."""
        # Use a simple object with nested attr
        inner = MagicMock()
        inner.email = "inner@example.com"
        instance = MagicMock()
        instance.owner = inner

        handler = _ModelSignalHandler(
            title={"en": "t"}, body={"en": "b"}, recipients="owner"
        )
        resolved = handler._resolve_recipients(instance)
        assert resolved is inner

    def test_resolve_recipients_invalid_path_raises(self, user):
        instance = MagicMock(spec=[])  # no attributes
        handler = _ModelSignalHandler(
            title={"en": "t"}, body={"en": "b"}, recipients="nonexistent_field"
        )
        with pytest.raises(RecipientFieldError):
            handler._resolve_recipients(instance)

    def test_resolve_recipients_direct_object(self, user):
        handler = _ModelSignalHandler(
            title={"en": "t"}, body={"en": "b"}, recipients=user
        )
        resolved = handler._resolve_recipients(MagicMock())
        assert resolved is user

    def test_per_instance_old_instances_dict(self):
        """Each handler has its own _old_instances dict (no class-level sharing)."""
        h1 = _ModelSignalHandler(title={}, body={}, recipients=None)
        h2 = _ModelSignalHandler(title={}, body={}, recipients=None)
        h1._old_instances["key"] = "value"
        assert "key" not in h2._old_instances

    def test_notify_calls_send_for_single_recipient(self, user):
        mock_service = MagicMock()
        handler = _ModelSignalHandler(
            title={"en": "t"}, body={"en": "b"},
            recipients=user, service=mock_service,
        )
        handler._notify(user)
        mock_service.send.assert_called_once()

    def test_notify_calls_send_many_for_list(self, user, user2):
        mock_service = MagicMock()
        handler = _ModelSignalHandler(
            title={"en": "t"}, body={"en": "b"},
            recipients=[user, user2], service=mock_service,
        )
        handler._notify(user)
        mock_service.send_many.assert_called_once()

