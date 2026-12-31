# Background processing and caching

## Celery runtime

`config/celery.py` loads Django settings and autodiscovers app tasks. Compose runs a worker and Beat process. The broker is Redis database 0 and results use Redis database 1. Celery JSON serialization is configured; Beat schedules are declared in `config/settings.py`.

| Task | Schedule/dispatch | Behavior |
|---|---|---|
| `boards.tasks.advance_expired_board_sprints` | Every 60 seconds from Beat | Recalculates current sprint from sprint-one start and duration for unarchived boards; conditional update protects against concurrent edits. |
| `boards.tasks.send_due_card_reminders` | Every 60 seconds from Beat | Locks up to 500 due pending reminders; cancels stale/inapplicable reminders or creates in-app notification and marks eligible reminders sent. |
| `boards.tasks.purge_expired_notifications` | Every 24 hours from Beat | Deletes read notifications older than 30 days and unread notifications older than 90 days. |
| `boards.tasks.generate_card_embedding_task` | Enqueued by card `post_save` signal after commit when a card is created or title/description changes | Calls configured embedding provider and upserts `CardEmbedding`; retries exceptions with backoff up to five retries. |

The embedding signal dispatches through `transaction.on_commit`, so rolled-back card writes are not queued. Other scheduled tasks are not shown as transactionally dispatched from an API request. No invitation-expiration task is present.

## Redis responsibilities

Redis services are deliberately separated in Compose:

- **Celery Redis** is configured for task broker and result backend. `RecentService` also writes recent board/workspace IDs to Redis database 0 through `CELERY_BROKER_URL`; each user/kind is a sorted set capped at 20 entries, with no expiry set by this service. This Redis service has no persistence volume in the Compose file, so recent-item history is ephemeral in the supplied setup.
- **Cache Redis** serves the `burndown` Django cache alias used by board, retrospective, and burndown response caches through `CacheHelper`. It has a 64 MB Redis `maxmemory`, `allkeys-lru`, persistence disabled, and 96 MB Compose memory limit. Its eviction or outage is isolated from Celery and recent-item data, which use the other Redis service.
- Django's default cache alias is process-local `LocMemCache`; the application helpers explicitly use the separate `burndown` alias. `BoardCache` separates owned-board lists from board-scoped reads and includes user IDs/query parameters in cache keys. `RetrospectiveCache` uses board invalidation with user/admin-specific parameters. `BurndownCache` keys by board, sprint, and optional member/date filters.

`core.cache_helper.CacheHelper` stores JSON-compatible values with namespaced keys and scoped generation-based invalidation. It uses a short cache lock to reduce duplicate loads, enforces a maximum entry size, discards malformed values, and falls back to the database loader on Redis read/write/lock errors. Burndown entry reads cache serialized rows by board, sprint, and optional member/date filters; writes invalidate that board/sprint group with `transaction.on_commit`.

### Cache key and value behavior

The helper builds keys under `cache:v1:{namespace}:`. Group keys identify an invalidation scope; entry keys combine that group, its current generation, and all result parameters. Group and parameter objects are hashed from canonical JSON (sorted keys and compact separators), so key names stay bounded and equivalent dictionaries produce the same digest. A 16-byte random token identifies each generation. The group-generation key lasts for `max(3 × entry TTL, 60 seconds)`; entry values use the configured cache TTL, which defaults to 30 seconds. Advancing a generation makes the previous generation's entries unreachable without scanning Redis. Entries then expire through their own TTL.

The cache payload is compact UTF-8 JSON using Django's JSON encoder, not Python pickle. The configured `BURNDOWN_CACHE_MAX_ENTRY_BYTES` limit (131,072 bytes by default) applies to the serialized payload. Values over the limit are returned to the caller but are not stored. Non-JSON-serializable values likewise bypass caching. Cache hits and successfully serialized misses return the JSON-decoded form, so callers should provide JSON-shaped data and should not rely on Python-only types such as tuples surviving a cache round trip unchanged. If caching is disabled, or Redis operations fail, the loader result is returned directly. Malformed stored JSON is deleted and treated as a miss.

The lock TTL is three seconds. A caller that loses the lock polls ten times at 10 ms intervals for the winner's value; if it is still absent after 100 ms, that caller also runs the loader. The lock therefore reduces duplicate work during ordinary concurrent misses but does not guarantee single-flight loading when a load takes longer than the wait window. Loader exceptions propagate. Cache failures do not make Redis authoritative for application data, though a failed invalidation can leave stale entries reachable until expiry; invalidation errors are logged and do not undo the committed database write.

### Cached response scopes and authorization

The wrappers define the result dimensions included in each cache key:

| Wrapper | Invalidation group | Entry parameters |
|---|---|---|
| `BoardCache` board responses | Board ID | Endpoint name, user ID, and endpoint-specific request parameters |
| `BoardCache` owned-board list | User ID | Fixed `owned-boards` endpoint and user ID |
| `RetrospectiveCache` list/detail | Board ID | Endpoint, user ID, admin flag, and retrospective ID for detail reads |
| `BurndownCache` daily entries | Board ID and sprint number | Optional member ID, `date_from`, and `date_to` filters |

The user and admin dimensions prevent one user's or role's serialized representation from being reused for another. The view paths still establish board membership/access and, for retrospective detail, visibility before calling the cache. Cached data therefore does not replace authorization checks. For burndown, the cached portion is only the serialized daily-entry rows; the view recalculates sprint access state, card totals, completion totals, members, cards, and the current day for each request. The chart response and CSV export share the filtered entry-row cache, while their outer response formats are built separately.

### Invalidation coverage and timing

Board response invalidation is registered with `transaction.on_commit` from `boards/signals.py` for saves/deletes of boards, members, lists, done labels, cards, attachments, checklists, checklist items, and comments, plus card assignee/label and board favorite many-to-many changes. A board save also advances the owned-list generation for the board's current owner. The board-scoped invalidation is intentionally broad: every cached endpoint and filter combination for that board becomes unreachable together.

Retrospective create/update/delete and burndown entry/access writes invalidate their relevant board or board/sprint group after commit in their write paths. Those two apps do not rely on the board model-signal set for their own records. A newly added write path must therefore either be covered by an existing board signal or explicitly invalidate the corresponding wrapper scope. When cache reads are disabled, invalidation still advances the generation so that re-enabling the cache cannot revive pre-write entries. The helper does not eagerly delete old-generation entries; normal TTL expiry reclaims them.

The burndown cache defaults to enabled, 30-second entry TTL, and 131,072-byte maximum entry. `BURNDOWN_CACHE_ENABLED`, `BURNDOWN_CACHE_TTL_SECONDS`, `BURNDOWN_CACHE_MAX_ENTRY_BYTES`, and `BURNDOWN_CACHE_URL` are configurable.

## External calls and files

SMS.IR is called synchronously during OTP sending. Embeddings are generated asynchronously for changed cards; semantic query embeddings are generated synchronously during a semantic-search request. A provider error is surfaced as an SMS gateway failure for OTP, a retried task for card embedding, or HTTP 503 `SemanticSearchUnavailable` for semantic search.

Uploaded files use Django media storage under `/app/media` in Compose and a named volume. No background file-processing service, object store, or media CDN is configured.
