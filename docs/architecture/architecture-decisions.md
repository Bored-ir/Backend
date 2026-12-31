# Architecture decisions

This file consolidates decisions that can be inferred from the current code and configuration. “Accepted” means the approach is implemented in this repository; it does not claim that a historical approval record exists. Where rationale or alternatives are not recorded in source, they are labeled as inferred rather than attributed to the original authors.

### ADR-001: Django and Django REST Framework as a modular backend

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** The repository needs one HTTP backend for accounts and several collaborating product domains.

**Decision:** Use one Django project with DRF and domain apps: `accounts`, `boards`, `retrospectives`, `burndown`, and `core`. Use serializers for much of request validation/response shaping and services for reusable or domain-heavy operations. The service boundary is selective: some views directly query or update ORM models.

**Alternatives:** A frontend-facing GraphQL service, separate deployable services per domain, or a strict service-only application layer are plausible alternatives. The repository does not record these as considered options.

**Consequences:** A single deployment and shared transaction/model layer simplify domain integration. Apps remain logical boundaries rather than independently scalable services; direct ORM work in views means business rules are not uniformly isolated in services.

**Implementation References:** `config/settings.py`; `config/urls.py`; `accounts/`, `boards/`, `retrospectives/`, `burndown/`, `core/`; representative service modules under each app.

### ADR-002: PostgreSQL as the authoritative relational store

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Accounts, memberships, board content, invitations, notifications, sprint data, and token blacklist state need durable relational constraints and transactions.

**Decision:** Django's default database is PostgreSQL, configured through `DATABASE_URL` or `POSTGRES_*`. Django models and migrations define persistence. The configured Compose service uses PostgreSQL 16 and a named data volume.

**Alternatives:** SQLite, a different relational database, or splitting particular domains into independent stores are plausible options; no record of a selection process was found.

**Consequences:** Foreign keys, uniqueness constraints, row locks, and transactions support domain consistency. Local Compose persistence depends on its database volume, which must be managed separately from uploaded media. Card embeddings are stored as JSON and semantic similarity is computed in Python rather than through PostgreSQL vector operations.

**Implementation References:** `config/settings.py` (`DATABASES`); `compose.yaml` (`db`, `postgres_data`); `accounts/models.py`; `boards/models.py`; `retrospectives/models.py`; `burndown/models.py`; app migrations.

### ADR-003: Short-lived access JWT with rotating refresh JWT in an HttpOnly cookie

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Protected REST requests need account authentication, while the backend keeps refresh credentials out of JavaScript-readable response data.

**Decision:** Login returns a 15-minute access JWT in JSON and sets a seven-day refresh JWT in an `HttpOnly`, `SameSite=Lax` cookie scoped to `/api/accounts/`. The cookie is `Secure` when `DEBUG` is false. SimpleJWT uses HS256, rotates refresh tokens, and blacklists the previous refresh token. Refresh and logout read the cookie without requiring an access token; logout attempts to blacklist it and clears the cookie.

**Alternatives:** Server-side sessions, opaque access tokens, or returning both JWTs in JSON are plausible alternatives. No source record establishes that these were evaluated. The separate frontend (`Bored-ir/Frontend`) keeps the access token in memory and sends the refresh cookie with `credentials: include`.

**Consequences:** Access credentials are sent in the Bearer authorization header, and refresh credentials are not exposed through `document.cookie`. Cookie delivery depends on client/origin configuration. The custom refresh/logout views do not implement a separate CSRF-token check; concurrent refresh coordination is not implemented in these views. SimpleJWT's blacklist app persists token state in PostgreSQL.

**Implementation References:** `config/settings.py` (`SIMPLE_JWT`, `JWT_*`); `accounts/views/login.py`; `accounts/views/token.py`; `accounts/views/logout.py`; `accounts/serializers/login.py`; `core/authentication.py`.

### ADR-004: Database-backed one-time codes delivered by SMS.IR

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Registration and password recovery require phone ownership verification.

**Decision:** Generate a six-digit code with Python `secrets`, store it in the `OTP` table with purpose, destination, attempt count, and a five-minute expiry, and send it through SMS.IR. A new code marks older unused codes for the same destination and purpose as used. Verification locks the latest matching OTP row; wrong codes increment attempts up to the configured limit of five. Registration OTP verification consumes the code, while password-reset verification marks the code verified and reset later consumes it.

**Alternatives:** A third-party OTP state store, hashed codes, or a distinct challenge service could be used; the repository does not document these as considered. The current database stores the OTP value in plaintext.

**Consequences:** Verification state is transactional and survives process restarts. Delivery is synchronous, so a provider error delays the request; because the OTP row is created first, a failed SMS may leave a valid row until expiry or a later send. There are no DRF throttle classes in settings, so application-level send throttling is not configured. CAPTCHA is required for both registration and forgot-password OTP requests; an unavailable external provider with no local fallback returns 503. The forgot-password serializer also reveals whether a phone belongs to an account.

**Implementation References:** `accounts/models.py` (`OTP`); `accounts/services/otp_service.py`; `accounts/services/captcha_service.py`; `accounts/views/otp.py`; `accounts/views/password_forgot.py`; `accounts/views/verify_reset_otp.py`; `accounts/views/register.py`; `config/settings.py` (`OTP_*`, `CAPTCHA_*`, `SMS_IR_API_KEY`).

### ADR-005: Separate Redis services for Celery state and disposable API caching

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Background task messages/results and recent-item state have different operational needs from short-lived API response caching.

**Decision:** Use the `redis` Compose service for Celery broker/result URLs and `RecentService` sorted sets. Use a separate `redis-cache` service for the Django `burndown` cache alias. Board, retrospective, and burndown cache wrappers use `CacheHelper` on that alias. Cache values are JSON; scoped generation changes invalidate groups without scanning Redis. Cache reads are not authoritative, and failures generally fall back to the loader.

**Alternatives:** A single Redis service, database-backed cache, or no response cache are plausible alternatives; no historical comparison was found.

**Consequences:** LRU eviction or outage in cache Redis does not directly remove Celery messages from the broker service. Both Redis services have persistence disabled in the supplied Compose configuration; recent-item history and task broker state therefore depend on their runtime lifecycle. The alias name `burndown` is shared by all response-cache wrappers. Recent IDs share the broker Redis DB 0.

**Implementation References:** `compose.yaml` (`redis`, `redis-cache`); `config/settings.py` (`CACHES`, Celery URLs); `core/cache_helper.py`; `boards/services/board_cache.py`; `retrospectives/services/retrospective_cache.py`; `burndown/services/burndown_cache.py`; `boards/services/recent_service.py`.

### ADR-006: Celery worker and Beat for selected asynchronous and periodic work

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Some work is triggered after a database change, while maintenance and delivery tasks must run periodically.

**Decision:** Run a Celery worker and a separate Celery Beat process using the Redis broker. Card embedding work is dispatched after a card create/title/description change commits. Beat publishes sprint advancement and reminder delivery every minute and notification cleanup daily.

**Alternatives:** Synchronous request work, another task queue, or an external scheduler are possible alternatives; the repository does not record them as considered.

**Consequences:** Worker/provider failure can delay background embedding and scheduled work without blocking the original card write. The API still creates semantic query embeddings synchronously. Compose's Beat schedule uses a file under `/tmp`; no durable scheduler database is configured here. The provided Compose API process is a development server, so this is not a claim about production process topology.

**Implementation References:** `config/celery.py`; `config/settings.py` (`CELERY_*`, `CELERY_BEAT_SCHEDULE`); `compose.yaml` (`celery`, `celery-beat`); `boards/signals.py`; `boards/tasks.py`; `boards/services/embedding_service.py`.

### ADR-007: Application-level authorization with board-scoped roles

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** Users can have different rights on different boards, and public boards expose only selected read operations to authenticated nonmembers.

**Decision:** Authenticate API requests with JWT and DRF's default `IsAuthenticated`; enforce most product authorization in board and domain services/views. A board owner is represented by `Board.owner`; `BoardMember` stores board-scoped `admin` or `observer` roles. Endpoint checks can further restrict operations. Public-board status grants no blanket permission and does not bypass membership checks in invitations, activity, burndown, or retrospectives.

**Alternatives:** A global product role, a single centralized permission class, or resource-policy framework are plausible alternatives. No evidence shows these were historically evaluated.

**Consequences:** The model reflects per-board authority and supports different memberships for the same user. Authorization is route-specific and some views access ORM directly, so each endpoint must be inspected; `is_staff`/`is_superuser` are separate Django administration flags. The frontend is not a security boundary; the separate frontend (`Bored-ir/Frontend`) renders roles from API responses.

**Implementation References:** `config/settings.py` (`REST_FRAMEWORK`); `core/authentication.py`; `boards/models.py` (`Board`, `BoardMember`); `boards/services/board_service.py`; `boards/views/invitation_views.py`; `burndown/services/burndown_service.py`; `retrospectives/services/retrospective_service.py`.

### ADR-008: Local media storage and external semantic embeddings

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** The product accepts profile/board/card files and offers semantic card search.

**Decision:** Use Django file fields and local media storage mounted from the `media_data` Docker volume in the supplied Compose setup. Call an external OpenAI-compatible embeddings API. Store card embedding vectors and source/model snapshots in JSON and compute cosine similarity in Python.

**Alternatives:** Object storage/CDN, a PostgreSQL vector extension, or another embedding provider are plausible alternatives; no historical evaluation was found. Although `pgvector` is a dependency, the implementation does not use its database operations.

**Consequences:** Database backup and media backup are separate. File bytes are local to the configured storage backend. Embedding generation and semantic search depend on external provider availability; card embedding generation is asynchronous, while query embedding is synchronous. Python search processes eligible board embeddings in application memory/CPU.

**Implementation References:** `compose.yaml` (`media_data`); `config/settings.py` (`MEDIA_ROOT`, `AI_*`); `boards/models.py` (`CardEmbedding`, file fields); `boards/services/embedding_service.py`; `boards/services/semantic_search_service.py`.
