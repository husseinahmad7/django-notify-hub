"""
Tests for django_notify_hub.models.Notification
"""
import pytest
from django.contrib.auth import get_user_model

from django_notify_hub.models import Notification, NotificationTemplate
from django_notify_hub.types import NotificationPriority, NotificationStatus

User = get_user_model()


@pytest.mark.django_db
class TestNotificationModel:
    def test_create_notification(self, user):
        n = Notification.objects.create(
            to_user=user,
            override_title={"en": "Hello"},
            override_body={"en": "World"},
            custom_channel="dummy",
            custom_priority=NotificationPriority.NORMAL.value,
        )
        assert n.pk is not None
        assert n.status == NotificationStatus.PENDING.value
        assert n.is_read is False
        assert n.priority == NotificationPriority.NORMAL.value
        assert n.template is None

    def test_str_representation(self, notification):
        s = str(notification)
        assert "Test Notification" in s
        assert "pending" in s

    def test_get_title_english(self, notification):
        assert notification.get_title("en") == "Test Notification"

    def test_get_title_arabic(self, notification):
        assert notification.get_title("ar") == "إشعار تجريبي"

    def test_get_title_fallback_to_first_available(self, notification):
        # French not stored → should fall back to first value (en)
        result = notification.get_title("fr")
        assert result == "Test Notification"

    def test_get_body_english(self, notification):
        assert notification.get_body("en") == "This is a test."

    def test_get_body_fallback(self, notification):
        assert notification.get_body("xx") == "This is a test."

    def test_mark_read_changes_status(self, notification):
        assert notification.is_read is False
        notification.mark_read()
        notification.refresh_from_db()
        assert notification.is_read is True
        assert notification.status == NotificationStatus.READ.value

    def test_mark_read_idempotent(self, read_notification):
        # Calling mark_read on an already-read notification should not raise
        read_notification.mark_read()
        read_notification.refresh_from_db()
        assert read_notification.is_read is True

    def test_cascade_delete_with_user(self, db, user):
        Notification.objects.create(
            to_user=user,
            override_title={"en": "Temp"},
            override_body={"en": "Body"},
            custom_channel="dummy",
        )
        pk = user.pk
        user.delete()
        assert Notification.objects.filter(to_user_id=pk).count() == 0

    def test_default_ordering_newest_first(self, db, user):
        import time
        n1 = Notification.objects.create(
            to_user=user,
            override_title={"en": "First"},
            override_body={"en": "b"},
            custom_channel="dummy",
        )
        time.sleep(0.01)
        n2 = Notification.objects.create(
            to_user=user,
            override_title={"en": "Second"},
            override_body={"en": "b"},
            custom_channel="dummy",
        )
        qs = list(Notification.objects.filter(to_user=user))
        assert qs[0].pk == n2.pk  # newest first

    def test_to_user_required(self):
        """to_user ForeignKey must be non-null (enforced at the model schema level)."""
        field = Notification._meta.get_field("to_user")
        assert not field.null, "to_user must be NOT NULL"
        assert not field.blank, "to_user must be required"

    def test_get_title_non_dict_falls_back_to_str(self, db, user):
        """Defensive: if title is not a dict, get_title returns str."""
        n = Notification(
            to_user=user,
            override_title="Plain string",
            override_body={"en": "b"},
            custom_channel="dummy",
        )
        assert n.get_title() == "Plain string"

    def test_template_backed_notification_uses_lang(self, db, user):
        template = NotificationTemplate.objects.create(
            title={"en": "Hello", "ar": "مرحبا"},
            body={"en": "World", "ar": "العالم"},
            data={"shared": True},
            priority="high",
            channel="websocket",
        )
        n = Notification.objects.create(to_user=user, template=template, lang="ar")

        assert n.get_title() == "مرحبا"
        assert n.get_body() == "العالم"
        assert n.data == {"shared": True}
        assert n.priority == "high"
        assert n.channel == "websocket"

    def test_override_title_wins_over_template(self, db, user):
        template = NotificationTemplate.objects.create(
            title={"en": "Template"},
            body={"en": "Body"},
            channel="dummy",
        )
        n = Notification.objects.create(
            to_user=user,
            template=template,
            lang="en",
            override_title={"en": "Custom"},
        )

        assert n.get_title() == "Custom"

    def test_meta_app_label(self):
        assert Notification._meta.app_label == "django_notify_hub"

    def test_priority_choices_match_enum(self):
        choices = {c[0] for c in Notification._meta.get_field("custom_priority").choices}
        enum_values = {p.value for p in NotificationPriority}
        assert choices == enum_values

    def test_status_choices_match_enum(self):
        choices = {c[0] for c in Notification._meta.get_field("status").choices}
        enum_values = {s.value for s in NotificationStatus}
        assert choices == enum_values

