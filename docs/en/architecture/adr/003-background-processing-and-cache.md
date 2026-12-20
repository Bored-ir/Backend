# ADR 003: Separate asynchronous work from burndown cache

- **Status:** Observed in current source and Compose configuration
- **Evidence:** `compose.yaml`, `config/settings.py`, `config/celery.py`, `core/cache_helper.py`

## Observed decision

Celery uses one Redis service for the broker and result backend. Burndown display-row caching uses a separate Redis service with a bounded memory limit, LRU eviction, and no persistence. Cache values are JSON; cache misses and Redis failures fall back to database loading.

## Consequences

Cache eviction cannot remove task messages from the broker service. Cache is explicitly non-authoritative. Celery tasks handle reminders, notification retention, sprint advancement, and card embeddings; Beat schedules the first three. The cache is currently used by burndown entry reads, while retrospective caching has its own app-level implementation.
