# Runtime configuration, tests, and observability

## Runtime configuration

`config/settings.py` loads `.env` from the project root using `django-environ`. The primary configuration inputs and their actual consumers are:

| Setting | Use |
|---|---|
| `SECRET_KEY` | Required; signs Django and HS256 SimpleJWT tokens. |
| `DEBUG` | Defaults to false if unset; controls refresh-cookie `Secure` (`not DEBUG`). |
| `DATABASE_URL` or `POSTGRES_*` | PostgreSQL connection. `DATABASE_URL` takes precedence; individual variables build the fallback URL. |
| `SMS_IR_API_KEY` | Optional at startup, required when sending an OTP; missing key causes SMS send failure. |
| `FRONTEND_URL` | Optional; defaults to `http://localhost:3000`, used for generated invite-link URLs. |
| `CELERY_BROKER_URL` | Celery broker and, separately, `RecentService` sorted-set storage. |
| `CELERY_RESULT_BACKEND` | Celery result backend. |
| `BURNDOWN_CACHE_*` | Enables/configures bounded Redis cache and maximum JSON entry size. The cache alias is also used by board and retrospective wrappers. |
| `AI_API_KEY`, `AI_API_BASE_URL`, `AI_EMBEDDING_MODEL` | Optional until embedding/search is requested; defaults to an OpenAI-compatible endpoint and `text-embedding-3-small`. |
| `DJANGO_LOG_LEVEL` | Root application log level; defaults to `INFO`. |

`ALLOWED_HOSTS` is assigned `['*']` in settings; the similarly named values in `.env.example` are not read into that setting by the shown configuration. `CSRF_TRUSTED_ORIGINS` is a fixed list of the KarBoard API and frontend HTTPS origins. These are the repository's current settings, not a statement about overrides or ingress controls in a deployment.

The `.env.example` includes database, SMS, frontend URL, Celery, and cache values. AI settings have code defaults but are not shown in that example. Email uses Django's console backend. Compose has no reverse proxy or TLS termination service. `compose.yaml` runs Django's development server under `debugpy`; it should be understood as the repository's Compose runtime, not evidence that a production WSGI/ASGI topology is configured here. Both WSGI and ASGI entrypoints exist, but no separate application-server container is declared.

## Tests and CI evidence

Tests are organized by Django app under `accounts/tests`, `boards/tests`, `burndown/tests`, and `retrospectives/tests`, with pytest configured in `pytest.ini`. `config/test_settings.py` imports normal settings, sets the test database name to `test_karboard`, and expects the Compose database host. The suite uses pytest-django, factories, and coverage. `compose.yaml` defines a one-shot `test` service; `scripts/test.sh` starts the database and invokes that service. The configured DRF defaults contain authentication and permission classes but no throttling classes; deployment-level rate limits are outside this repository's settings.

GitHub Actions (`.github/workflows/tests.yml`) runs on pull requests and pushes targeting `develop`. It creates a CI `.env`, validates Compose config, builds the CI image, runs the test script, then removes Compose volumes. `compose.ci.yaml` and `Dockerfile.ci` define the CI variant.

Existing test names show coverage for OTP/CAPTCHA and logging, board CRUD/dashboard/list semantics and access, activity sanitization/export, invitation/member behavior, retrospective moderation and reactions, burndown access and filtering, reminders, and service-level search/embedding behavior. These are areas with tests present, not a claim that every branch or integration is covered. This documentation pass inspected test files but did not execute tests.

## Logging and request tracing

`core.logging.JSONFormatter` emits JSON-line records to stdout through the configured console handler. The request middleware assigns a server-generated UUID, logs route template, method, status, and duration, and responds with `X-Request-ID`. `LoggingJWTAuthentication` adds the resolved user ID to request logging context. `core.celery_logging` propagates request context into task logs when tasks are enqueued in a request; scheduled work has no request ID.

The formatter redacts known sensitive structured field names and common token/secret patterns. It does not log request bodies, OTPs, tokens, phone numbers, or private card content by design. The README cautions that arbitrary free text cannot be guaranteed safe; exception output omits exception messages and source lines while retaining exception type and stack locations. The test suite includes focused checks for redaction, request IDs, async isolation, JWT context, and Celery context propagation.

## Migrations and startup ordering

Compose's `migrate` service runs `python manage.py migrate --noinput` after PostgreSQL passes its health check. API and worker processes depend on migration completion. The test service uses `config.test_settings`. Board migration filenames contain parallel numbered branches and explicit merge migrations; the migration graph, not lexical filename order, is authoritative.

## Operational boundaries worth knowing

- PostgreSQL uses a named volume in local Compose; media bytes use a separate named volume. Backing up one does not back up the other.
- Celery broker/results and recent-item Redis data share one service, and that service has no persistent volume in Compose. Burndown/API response cache has a separate Redis service.
- The project has no configured email provider, public media-serving proxy, object store, metrics exporter, or health-check dependency beyond the HTTP health endpoint and Compose database/Redis checks.
- `core/ERD/er.html` and JSON assets are static generated/reference artifacts. Django model/migration code remains the source for the deployed schema.
