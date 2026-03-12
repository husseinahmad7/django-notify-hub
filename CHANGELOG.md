# Changelog

## 0.1.1

- Added reusable Django admin registration for `NotificationTemplate`
- Added richer callable/shared-template smoke coverage in the fresh Django test project
- Added a packaged `websocket` extra for Django Channels and included it in the `all` extra

## 0.1.0

- Initial standalone package release
- Added repository, service, facade, REST API, admin, and signal registry
- Added Dummy, Email, and FCM backends
- Added optional WebSocket backend with Django Channels integration hooks
- Added template-backed notification persistence with per-user override fields
- Added localized title/body resolution helpers and compatibility properties on persisted notifications
- Added optional Celery async dispatch with retry/backoff behavior
- Added test suite covering models, API, services, repository, and backends