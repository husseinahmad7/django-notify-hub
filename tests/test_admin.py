"""Tests for reusable admin registrations."""

from django.contrib import admin

from django_notify_hub.admin import NotificationAdmin, NotificationTemplateAdmin
from django_notify_hub.models import Notification, NotificationTemplate


def test_notification_admin_registered():
    assert admin.site.is_registered(Notification)
    assert isinstance(admin.site._registry[Notification], NotificationAdmin)


def test_notification_template_admin_registered():
    assert admin.site.is_registered(NotificationTemplate)
    assert isinstance(admin.site._registry[NotificationTemplate], NotificationTemplateAdmin)