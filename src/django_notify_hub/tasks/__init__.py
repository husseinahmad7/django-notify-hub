"""
Celery tasks for async notification delivery.

Requires: pip install django-notify-hub[celery]

If Celery is not installed, the service layer falls back to synchronous delivery.
"""
try:
    from django_notify_hub.tasks.tasks import send_notification_task, send_many_notifications_task

    __all__ = ["send_notification_task", "send_many_notifications_task"]
except ImportError:
    # Celery not installed – tasks not available
    __all__ = []

