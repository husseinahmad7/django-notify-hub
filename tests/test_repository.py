"""
Tests for NotificationRepository — Repository Pattern coverage.
"""
from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model

from django_notify_hub.models import Notification, NotificationTemplate
from django_notify_hub.repositories import NotificationRepository
from django_notify_hub.types import NotificationChannel, NotificationPayload, NotificationPriority, NotificationStatus

User = get_user_model()


@pytest.fixture
def payload():
    return NotificationPayload(
        title={"en": "Repo Test"},
        body={"en": "Testing repository."},
        priority=NotificationPriority.NORMAL,
        channels=(NotificationChannel.DUMMY,),
    )


@pytest.mark.django_db
class TestNotificationRepositoryCreate:
    def test_create_returns_notification(self, user, payload):
        n = NotificationRepository.create(payload, user, channel="dummy")
        assert n.pk is not None
        assert n.to_user == user
        assert n.title == {"en": "Repo Test"}
        assert n.channel == "dummy"
        assert n.template is None
        assert n.override_title == {"en": "Repo Test"}
        assert n.status == NotificationStatus.PENDING.value

    def test_bulk_create_returns_list(self, user, user2, payload):
        result = NotificationRepository.bulk_create(payload, [user, user2], channel="dummy")
        assert len(result) == 2
        assert Notification.objects.count() == 2
        assert NotificationTemplate.objects.count() == 1
        assert result[0].template_id == result[1].template_id
        assert result[0].title == {"en": "Repo Test"}

    def test_bulk_create_empty_recipients(self, payload):
        result = NotificationRepository.bulk_create(payload, [], channel="dummy")
        assert result == []

    def test_bulk_create_stores_recipient_language(self, user, user2, payload):
        user.language = "ar"
        user2.language = "fr"

        NotificationRepository.bulk_create(payload, [user, user2], channel="dummy")

        langs = list(Notification.objects.order_by("to_user_id").values_list("lang", flat=True))
        assert sorted(langs) == ["ar", "fr"]


@pytest.mark.django_db
class TestNotificationRepositoryRead:
    def test_get_for_user_returns_only_their_notifications(self, user, user2, payload):
        NotificationRepository.create(payload, user, channel="dummy")
        NotificationRepository.create(payload, user2, channel="dummy")
        qs = NotificationRepository.get_for_user(user)
        assert all(n.to_user_id == user.pk for n in qs)
        assert qs.count() == 1
        assert qs.first().template is None

    def test_get_unread_count(self, user, payload):
        NotificationRepository.create(payload, user, channel="dummy")
        NotificationRepository.create(payload, user, channel="dummy")
        count = NotificationRepository.get_unread_count(user)
        assert count == 2

    def test_get_unread_count_excludes_read(self, user, read_notification):
        count = NotificationRepository.get_unread_count(user)
        assert count == 0

    def test_get_stats_returns_dict_with_keys(self, user, payload):
        NotificationRepository.create(payload, user, channel="dummy")
        stats = NotificationRepository.get_stats()
        assert "total" in stats
        assert "unread" in stats
        assert "today" in stats
        assert stats["total"] >= 1


@pytest.mark.django_db
class TestNotificationRepositoryUpdate:
    def test_mark_read_returns_true(self, user, notification):
        result = NotificationRepository.mark_read(notification.pk, user)
        assert result is True
        notification.refresh_from_db()
        assert notification.is_read is True
        assert notification.status == NotificationStatus.READ.value

    def test_mark_read_wrong_user_returns_false(self, user2, notification):
        result = NotificationRepository.mark_read(notification.pk, user2)
        assert result is False

    def test_mark_read_already_read_returns_false(self, user, read_notification):
        result = NotificationRepository.mark_read(read_notification.pk, user)
        assert result is False

    def test_mark_many_read_returns_count(self, user, payload):
        n1 = NotificationRepository.create(payload, user, channel="dummy")
        n2 = NotificationRepository.create(payload, user, channel="dummy")
        updated = NotificationRepository.mark_many_read([n1.pk, n2.pk], user)
        assert updated == 2

    def test_mark_many_read_ignores_other_users(self, user, user2, payload):
        n = NotificationRepository.create(payload, user, channel="dummy")
        updated = NotificationRepository.mark_many_read([n.pk], user2)
        assert updated == 0

    def test_update_status(self, user, payload):
        n = NotificationRepository.create(payload, user, channel="dummy")
        result = NotificationRepository.update_status(n.pk, NotificationStatus.SENT.value)
        assert result is True
        n.refresh_from_db()
        assert n.status == NotificationStatus.SENT.value

    def test_update_status_nonexistent_returns_false(self):
        result = NotificationRepository.update_status(99999, "sent")
        assert result is False


@pytest.mark.django_db
class TestNotificationRepositoryDelete:
    def test_delete_old_read_notifications(self, user, payload):
        from django.utils import timezone
        from datetime import timedelta

        # Create a read notification older than 30 days
        n = NotificationRepository.create(payload, user, channel="dummy")
        n.is_read = True
        n.status = "read"
        n.created_at = timezone.now() - timedelta(days=35)
        n.save()

        deleted = NotificationRepository.delete_old_read(days=30)
        assert deleted == 1
        assert Notification.objects.filter(pk=n.pk).count() == 0

    def test_delete_old_read_keeps_recent(self, user, payload):
        n = NotificationRepository.create(payload, user, channel="dummy")
        n.is_read = True
        n.save()
        # Created just now — should NOT be deleted
        deleted = NotificationRepository.delete_old_read(days=30)
        assert deleted == 0

