# Django component view (C4 level 3)

The backend is one Django project with domain apps. Views do not uniformly delegate all business logic: board operations have a substantial service layer, while several account, invitation, retrospective, and burndown handlers directly query or update ORM models.

```mermaid
flowchart TB
    http[DRF URL routing and views]
    accounts[accounts<br/>custom user, OTP, profile, JWT]
    boards[boards<br/>workspace, board, cards, invitations]
    retro[retrospectives<br/>lists, entries, reactions]
    burn[burndown<br/>daily entries and sprint access]
    core[core<br/>JWT logging, request middleware, JSON cache]
    services[Domain services<br/>business rules and query composition]
    orm[Django ORM / model layer]
    pg[(PostgreSQL)]
    redis[(Redis cache / Celery broker)]
    celery[Celery tasks]
    ext[SMS.IR and embedding API]

    http --> accounts
    http --> boards
    http --> retro
    http --> burn
    http --> core
    accounts --> services
    boards --> services
    retro --> services
    burn --> services
    http --> orm
    services --> orm
    orm --> pg
    core --> redis
    services --> celery
    celery --> orm
    accounts --> ext
    celery --> ext
    boards --> ext
```

## App responsibilities and representative paths

| App | Responsibilities | Representative implementation |
|---|---|---|
| `accounts` | `accounts.User`, profile and OTP persistence, registration/login/password flows, avatar/resume/profile endpoints | `accounts/urls.py`, `accounts/views/`, `accounts/services/otp_service.py`, `accounts/serializers/` |
| `boards` | Workspaces, boards, members, invitations, notifications, cards, labels, comments, files, activities, reminders, semantic search | `boards/urls.py`, `boards/views/`, `boards/services/`, `boards/tasks.py` |
| `retrospectives` | Board sprint retrospectives, lists, member entries/reviews, reactions, read caching | `retrospectives/urls.py`, `retrospectives/views/`, `retrospectives/services/` |
| `burndown` | Sprint access state, daily member entries, computed board summary and CSV export | `burndown/urls.py`, `burndown/views/burndown_views.py`, `burndown/services/` |
| `core` | JSON logging context/format, request ID middleware, cache serializer/helper, health routes | `core/logging.py`, `core/middleware.py`, `core/cache_helper.py`, `core/urls.py` |

## Request path examples

**Board retrieval:** `config/urls.py` includes `boards.urls` under `/api/boards/`; `retrieve_board` and `BoardService.get_accessible_board` apply board access checks; serializers construct response data; ORM reads PostgreSQL. Some neighboring handlers query models directly, so the service-layer pattern is a convention, not a universal boundary.

**Burndown read:** `burndown_board` authenticates via global `LoggingJWTAuthentication`; `BurndownService` resolves membership and sprint access; the view aggregates `Card` rows and gets daily entries through `BurndownCache`; the serializer output is cached via `CacheHelper` in the dedicated Redis alias. Cache failures fall back to the database loader.

**OTP registration:** `SendOTPView` validates input and consumes CAPTCHA, calls `OTPService`, then calls SMS.IR. Registration later validates the OTP in `RegisterSerializer`, creates `User`, and the account post-save signal creates `Profile`.

Other system concerns are implemented as Django middleware, authentication, model signals, or scheduled tasks. They are not separate deployable services.

## Cross-cutting components and request behavior

- **Authentication:** `LoggingJWTAuthentication` subclasses SimpleJWT's JWT authentication and places the authenticated user ID in a logging context. It does not add a separate authorization policy.
- **Request logging:** the first configured middleware creates a UUID request ID, times the request, logs method/route/status/duration, sets `X-Request-ID`, and resets context variables. The user ID is populated by JWT auth for DRF requests; request bodies are not logged.
- **Signals:** `accounts.signals` creates a `Profile` when a `User` is created. `boards.signals` records card activity/notification side effects, synchronizes reminder state, deletes stored files on commit when model rows are deleted, and enqueues card embedding work after commit when title/description changes.
- **Validation:** DRF serializers own most input validation. Some services call `full_clean()` (board-list service); many model `clean()` methods are not automatically run by ordinary `.save()` calls. Treat serializer/service validation as endpoint-specific.
- **Recent-item store:** `RecentService` uses `CELERY_BROKER_URL` directly and stores up to 20 recent IDs per user/kind in Redis sorted sets. It shares the broker Redis database, but this is application state rather than a Celery task/result.
- **Cache namespaces:** board response cache (`boards:api`), owned board list cache (`boards:owned-list`), retrospective API cache (`retrospectives:api`), and burndown entry cache (`burndown:entries`) share `CacheHelper` but use independent groups and parameters.

For the actual route-to-view inventory and important request parameters, see [API surface inventory](08-api-surface.md). Domain workflows are expanded in [boards, cards, and retrospectives](../workflows/03-board-card-retrospective-flows.md).
