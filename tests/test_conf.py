"""
Tests for django_notify_hub.conf — AppSettings lazy proxy.
"""
import pytest

from django_notify_hub.conf import AppSettings, DEFAULTS, app_settings


class TestAppSettingsDefaults:
    def test_defaults_are_returned_when_no_user_settings(self, settings):
        settings.DJANGO_NOTIFY = {}
        app_settings.reload()

        assert app_settings.ASYNC is True  # default
        assert app_settings.CELERY_QUEUE == "notifications"
        assert app_settings.CELERY_MAX_RETRIES == 3
        assert app_settings.PAGINATION_PAGE_SIZE == 20
        assert app_settings.PAGINATION_MAX_PAGE_SIZE == 100

    def test_user_settings_override_defaults(self, settings):
        settings.DJANGO_NOTIFY = {
            "ASYNC": False,
            "CELERY_QUEUE": "my-queue",
            "PAGINATION_PAGE_SIZE": 50,
        }
        app_settings.reload()

        assert app_settings.ASYNC is False
        assert app_settings.CELERY_QUEUE == "my-queue"
        assert app_settings.PAGINATION_PAGE_SIZE == 50
        # Non-overridden defaults remain
        assert app_settings.CELERY_MAX_RETRIES == 3

    def test_invalid_attribute_raises_attribute_error(self):
        with pytest.raises(AttributeError, match="Invalid setting"):
            _ = app_settings.NONEXISTENT_KEY

    def test_reload_clears_cache(self, settings):
        settings.DJANGO_NOTIFY = {"CELERY_QUEUE": "queue-a"}
        app_settings.reload()
        assert app_settings.CELERY_QUEUE == "queue-a"

        settings.DJANGO_NOTIFY = {"CELERY_QUEUE": "queue-b"}
        app_settings.reload()
        assert app_settings.CELERY_QUEUE == "queue-b"

    def test_setting_changed_signal_triggers_reload(self, settings):
        """The Django test client's settings fixture emits setting_changed signal."""
        settings.DJANGO_NOTIFY = {"ASYNC": False}
        # The signal handler in conf.py should have cleared the cache
        assert app_settings.ASYNC is False

    def test_custom_appsettings_instance(self):
        custom = AppSettings({"MY_KEY": "default_val"})
        assert custom._defaults == {"MY_KEY": "default_val"}

    def test_defaults_dict_has_required_keys(self):
        required = {"BACKENDS", "DEFAULT_CHANNELS", "ASYNC", "CELERY_QUEUE",
                    "CELERY_MAX_RETRIES", "CELERY_RETRY_BACKOFF", "FCM_CREDENTIALS_FILE",
                    "WEBSOCKET_LAYER_ALIAS", "WEBSOCKET_EVENT_TYPE",
                    "WEBSOCKET_USER_GROUP_TEMPLATE", "WEBSOCKET_GROUP_RESOLVER",
                    "DEFAULT_PRIORITY", "PAGINATION_PAGE_SIZE", "PAGINATION_MAX_PAGE_SIZE"}
        assert required.issubset(DEFAULTS.keys())

