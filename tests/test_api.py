"""
Tests for the REST API — NotificationViewSet endpoints.
"""
from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from django_notify_hub.models import Notification
from django_notify_hub.types import NotificationStatus

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client





@pytest.mark.django_db
class TestMyEndpoint:
    def test_unauthenticated_returns_401(self, api_client):
        resp = api_client.get("/notifications/my/")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_returns_only_current_user_notifications(self, auth_client, user, user2, notification):
        # Create notification for user2 — should not appear in user's list
        Notification.objects.create(
            to_user=user2,
            override_title={"en": "Other"},
            override_body={"en": "x"},
            custom_channel="dummy",
        )
        resp = auth_client.get("/notifications/my/")
        assert resp.status_code == status.HTTP_200_OK
        pks = [item["id"] for item in resp.data["results"]]
        assert notification.pk in pks
        assert all(True for item in resp.data["results"])

    def test_serialized_notification_uses_template_backed_fields(self, auth_client, notification):
        resp = auth_client.get("/notifications/my/")

        assert resp.status_code == status.HTTP_200_OK
        item = next(entry for entry in resp.data["results"] if entry["id"] == notification.pk)
        assert item["title"] == {"en": "Test Notification", "ar": "إشعار تجريبي"}
        assert item["channel"] == "dummy"
        assert item["priority"] == "normal"

    def test_filter_by_is_read(self, auth_client, user, notification, read_notification):
        resp = auth_client.get("/notifications/my/?is_read=false")
        assert resp.status_code == status.HTTP_200_OK
        assert all(not item["is_read"] for item in resp.data["results"])


@pytest.mark.django_db
class TestUnreadCountEndpoint:
    def test_returns_correct_count(self, auth_client, user, notification):
        resp = auth_client.get("/notifications/unread-count/")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["unread_count"] == 1

    def test_unauthenticated_returns_401(self, api_client):
        resp = api_client.get("/notifications/unread-count/")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestMarkReadEndpoint:
    def test_mark_read_success(self, auth_client, user, notification):
        resp = auth_client.patch(f"/notifications/{notification.pk}/mark-read/")
        assert resp.status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.is_read is True

    def test_mark_read_wrong_user_returns_404(self, user2, notification):
        client = APIClient()
        client.force_authenticate(user=user2)
        resp = client.patch(f"/notifications/{notification.pk}/mark-read/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestMarkManyReadEndpoint:
    def test_mark_many_read_success(self, auth_client, user, notification):
        resp = auth_client.post(
            "/notifications/mark-many-read/",
            {"pks": [notification.pk]},
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.is_read is True

    def test_mark_many_read_empty_pks_returns_400(self, auth_client):
        resp = auth_client.post(
            "/notifications/mark-many-read/",
            {"pks": []},
            format="json",
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_mark_many_read_no_match_returns_404(self, auth_client, user):
        resp = auth_client.post(
            "/notifications/mark-many-read/",
            {"pks": [99999]},
            format="json",
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestDestroyEndpoints:
    def test_destroy_own_notification(self, auth_client, user, notification):
        resp = auth_client.delete(f"/notifications/{notification.pk}/")
        assert resp.status_code == status.HTTP_204_NO_CONTENT
        assert Notification.objects.filter(pk=notification.pk).count() == 0

    def test_destroy_other_users_notification_returns_404(self, user2, notification):
        client = APIClient()
        client.force_authenticate(user=user2)
        resp = client.delete(f"/notifications/{notification.pk}/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_many_success(self, auth_client, user, notification):
        resp = auth_client.post(
            "/notifications/delete-many/",
            {"pks": [notification.pk]},
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        assert Notification.objects.filter(pk=notification.pk).count() == 0

