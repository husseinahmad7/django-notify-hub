"""
URL configuration for tests — mounts the notification API under /notifications/.
"""
from django.urls import include, path

urlpatterns = [
    path("notifications/", include("django_notify_hub.api.urls")),
]

