# KarBoard Software Architecture

## Introduction

KarBoard is a Django REST backend for workspaces, collaborative boards, cards, sprint tracking, retrospectives, and board membership. The same backend supports phone-based account registration, JWT authentication, invitations, notifications, file uploads, and semantic card search. This document models the backend implementation in this repository and the separate KarBoard web frontend (`Bored-ir/Frontend`, a React 19 + Vite + TypeScript SPA); production topology beyond Compose is not assumed.

The main human actors are board owners, board admins, observers/members, authenticated nonmembers reading selected public-board data, and site operators using Django admin/deployment tools. The external providers found in settings and code are SMS.IR for OTP delivery and an OpenAI-compatible embedding API for card/query embeddings.

## Architecture Overview

KarBoard follows a modular monolith architecture: one Django/DRF API process hosts domain apps, with PostgreSQL as the system of record and separate Redis-backed roles for Celery and disposable response caching. A typical request enters the Compose `web` development server, passes URL routing, authentication/permission checks and view/serializer validation, then uses domain services and/or Django ORM queries; the ORM reads or writes PostgreSQL, and the view returns a DRF response. Selected side effects are sent to Celery after commit. OTP delivery and semantic embedding calls cross the system boundary to external providers. The frontend is a separate repository (`Bored-ir/Frontend`, React 19 + Vite + TypeScript SPA) that calls the API over HTTP.

## C4 Context Diagram

```mermaid
flowchart LR
    owner[Board owner]
    admin[Board admin]
    member[Observer / board member]
    public[Authenticated public-board reader]
    operator[Site operator / Django admin]
    client[KarBoard web frontend<br/>React 19 + Vite + TypeScript SPA<br/>separate repo: Bored-ir/Frontend]
    karboard[KarBoard backend system]
    sms[SMS.IR]
    embeddings[OpenAI-compatible embedding API]

    owner -->|Manage workspace, board, membership and invitations| client
    admin -->|Manage permitted board operations and invitations| client
    member -->|Use cards, comments, retrospectives and sprint tools| client
    public -->|Read selected public board data after sign-in| client
    client -->|HTTPS REST: JSON/multipart, Bearer access JWT, refresh cookie| karboard
    operator -->|Admin and deployment operations| karboard
    karboard -->|Synchronous OTP verification request| sms
    karboard -->|Card and semantic-query embedding requests| embeddings
```

KarBoard's system boundary is the backend API and its configured runtime. The web frontend is a separate deployable repository (`Bored-ir/Frontend`) that talks to the API over the documented HTTP contract. Public-board access applies only to routes whose backend checks allow it; it does not bypass member checks for every feature. Django `is_staff`/`is_superuser` are account flags used for site administration and are separate from board-scoped roles.

## C4 Container Diagram

In C4, a container is an independently running application or data store; it need not be a Docker container. The diagram distinguishes actual Compose processes and stores from external clients and providers.

```mermaid
flowchart LR
    browser[KarBoard web frontend<br/>React 19 + Vite + TypeScript SPA<br/>separate repo: Bored-ir/Frontend]
    api[Django REST API<br/>Python 3.12, Django, DRF<br/>Compose web service running dev runserver with debugpy]
    migrate[Migration job<br/>Django manage.py migrate --noinput]
    db[(PostgreSQL 16<br/>authoritative relational data)]
    broker[(Redis 7<br/>Celery broker DB 0, results DB 1<br/>and recent-item sets DB 0)]
    cache[(Redis 7<br/>bounded JSON response cache<br/>allkeys-lru with persistence disabled)]
    worker[Celery worker<br/>boards.tasks]
    beat[Celery Beat<br/>periodic task publisher]
    media[(Docker media_data volume<br/>Django local file storage at /app/media)]
    sms[SMS.IR provider]
    ai[OpenAI-compatible embedding API]

    browser -->|HTTP or HTTPS REST with JSON or multipart, Bearer JWT and refresh cookie| api
    migrate -->|Django migrations over ORM connection| db
    api -->|ORM / PostgreSQL protocol| db
    api -->|Celery task messages and recent-item Redis commands| broker
    beat -->|Publish scheduled task messages| broker
    worker <-->|Consume tasks / use results| broker
    worker -->|ORM / PostgreSQL protocol| db
    api <-->|JSON cache reads, writes and invalidation| cache
    api -->|Django FileField storage operations| media
    api -->|Synchronous OTP request over provider client| sms
    api -->|Synchronous semantic-query embedding request| ai
    worker -->|Asynchronous card-embedding request| ai
```

| Container or store | Responsibility and communication |
|---|---|
| External browser/client | Calls the API with REST requests. The expected client uses JSON or multipart requests, a Bearer access JWT, and the refresh cookie; client implementation and runtime are not in this repository. |
| Django REST API (`web`) | Django and DRF routes, validation, authentication, permission checks, domain operations, and response construction. The supplied Compose command is Django's development `runserver` under `debugpy`, exposed on port 8000; no separate production WSGI/ASGI server or reverse proxy is configured. |
| Migration job (`migrate`) | Runs `manage.py migrate --noinput` before API/worker startup after PostgreSQL is healthy. |
| PostgreSQL | System of record for users, OTPs, boards, memberships, invitations, notifications, cards, retrospectives, burndown data, and SimpleJWT blacklist records. Django connects through its configured database URL. |
| Celery Redis (`redis`) | Broker on Redis DB 0 and result backend on DB 1. `RecentService` also stores board/workspace IDs as sorted sets in DB 0. Compose configures no persistence volume for this service. |
| Cache Redis (`redis-cache`) | Separate `burndown` Django cache alias used by board, retrospective, and burndown cache wrappers. Compose limits Redis maxmemory to 64 MB with `allkeys-lru`, disables persistence, and sets a 96 MB container limit. |
| Celery worker (`celery`) | Executes discovered `boards.tasks`, including sprint advancement, reminder delivery, notification cleanup, and card embedding work; reads/writes PostgreSQL and calls the embedding API for card embeddings. |
| Celery Beat (`celery-beat`) | Publishes periodic task messages to the Celery broker; configured schedules include sprint advancement and reminder delivery every minute and notification cleanup daily. |
| Media volume (`media_data`) | Local Docker volume mounted at `/app/media` for avatars, resumes, attachments, and board backgrounds. The database stores file paths/metadata, not file bytes. No object-storage service or CDN is defined. |
| SMS.IR | External provider called synchronously for registration and password-recovery OTP delivery. The password-change OTP endpoint also attempts delivery, but reads `user.phone`; the custom user model exposes `phone_number`, so normal users receive a 400 before SMS is sent. |
| Embedding API | External OpenAI-compatible HTTP API; card embedding generation is dispatched to a worker after card commit, while semantic-query embedding is requested synchronously by the API. |

There is no frontend container, reverse proxy, or cloud file store in `compose.yaml`; the web frontend is a separate repository and deployable. Celery and the cache use distinct Redis services so cache eviction does not consume broker messages. Redis used for recent items shares the broker service. Compose exposes a development topology; deployment overrides are outside the repository's evidence.

## C4 Component Diagram

```mermaid
flowchart TB
    client[KarBoard web frontend<br/>React 19 + Vite + TypeScript SPA<br/>separate repo: Bored-ir/Frontend]
    routes[API layer<br/>config/urls.py, app urls.py, DRF views]
    serializers[DRF serializers<br/>request validation and response shaping]
    auth[Authentication and authorization<br/>LoggingJWTAuthentication, IsAuthenticated,<br/>endpoint/domain access checks]
    accounts[Accounts<br/>User, OTP, profile, login and JWT flows]
    boards[Boards<br/>workspace, board, member, invitation,<br/>card and notification operations]
    retro[Retrospectives<br/>sprint reviews, lists, entries and reactions]
    burn[Burndown<br/>sprint access and daily entries]
    services[Domain services<br/>OTP, board/member, retrospective,<br/>burndown and search rules]
    cache[Core cache and recent-item helpers<br/>JSON CacheHelper / RecentService]
    signals[Signals and task dispatch<br/>on-commit side effects]
    celery[Celery worker and Beat]
    orm[Django ORM and model layer]
    postgres[(PostgreSQL)]
    cacheRedis[(Cache Redis)]
    broker[(Celery/recent Redis)]
    media[(Django media storage)]
    sms[SMS.IR]
    ai[Embedding API]

    client -->|HTTP| routes
    routes --> serializers
    routes --> auth
    routes --> accounts
    routes --> boards
    routes --> retro
    routes --> burn
    accounts --> services
    boards --> services
    retro --> services
    burn --> services
    routes -->|some handlers query/update ORM directly| orm
    serializers --> orm
    services --> orm
    auth --> orm
    orm --> postgres
    accounts -->|OTP delivery| sms
    accounts -->|profile files| media
    boards -->|attachments/backgrounds| media
    boards --> signals
    signals -->|enqueue selected work after commit| broker
    celery -->|consume scheduled and event tasks| broker
    celery --> orm
    celery -->|card embedding| ai
    boards -->|semantic-query embedding| ai
    cache -->|response cache| cacheRedis
    boards --> cache
    retro --> cache
    burn --> cache
    cache -->|recent IDs| broker
```

The API layer is the route/view boundary; serializers validate incoming fields and shape many responses. `LoggingJWTAuthentication` resolves Bearer JWTs and adds the user ID to logging context. DRF's default permission is `IsAuthenticated`, while endpoint and domain code performs board-specific ownership, membership, role, public-read, retrospective visibility, and sprint-access checks. These rules are not one universal policy class.

The `accounts` app owns the custom phone-based user model, OTP/profile records, and account flows. `OTPService` handles OTP generation/verification and calls SMS.IR through the provider client. The `boards` app owns workspaces, boards, memberships, invitations, cards, and in-app notifications. The `retrospectives` and `burndown` apps own their sprint-specific persistence and view/service logic. Board operations use services substantially, but invitation, account, retrospective, and burndown views also contain direct ORM work; the service-layer boundary is selective rather than mandatory.

The Django ORM/model layer persists domain and token-blacklist state in PostgreSQL. The `core` cache helper writes JSON to the separate cache Redis alias; generation-based invalidation is scoped by wrapper. `RecentService` writes Redis sorted sets to the Celery broker Redis. Signals and views enqueue selected Celery work after transaction commit; Beat publishes periodic work, and workers use PostgreSQL and the embedding provider. File fields use Django storage backed by the Compose media volume.

### How the C4 Levels Fit

Level 1 identifies who and which external services interact with the KarBoard backend. Level 2 expands that system into the API, database, Redis roles, Celery processes, and media store actually configured by the repository. Level 3 shows the major Django app and cross-cutting component dependencies inside the API. The client appears as an external dependency at every level because its source and deployable unit were not found.

## Architecture Decisions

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

**Consequences:** The model reflects per-board authority and supports different memberships for the same user. Authorization is route-specific and some views access ORM directly, so each endpoint must be inspected; `is_staff`/`is_superuser` are separate Django administration flags. The frontend is not a security boundary; the separate frontend (`Bored-ir/Frontend`) renders roles from the API responses.

**Implementation References:** `config/settings.py` (`REST_FRAMEWORK`); `core/authentication.py`; `boards/models.py` (`Board`, `BoardMember`); `boards/services/board_service.py`; `boards/views/invitation_views.py`; `burndown/services/burndown_service.py`; `retrospectives/services/retrospective_service.py`.

### ADR-008: Local media storage and external semantic embeddings

**Status:** Accepted (implementation observed; historical approval unknown)

**Context:** The product accepts profile/board/card files and offers semantic card search.

**Decision:** Use Django file fields and local media storage mounted from the `media_data` Docker volume in the supplied Compose setup. Call an external OpenAI-compatible embeddings API. Store card embedding vectors and source/model snapshots in JSON and compute cosine similarity in Python.

**Alternatives:** Object storage/CDN, a PostgreSQL vector extension, or another embedding provider are plausible alternatives; no historical evaluation was found. Although `pgvector` is a dependency, the implementation does not use its database operations.

**Consequences:** Database backup and media backup are separate. File bytes are local to the configured storage backend. Embedding generation and semantic search depend on external provider availability; card embedding generation is asynchronous, while query embedding is synchronous. Python search processes eligible board embeddings in application memory/CPU.

**Implementation References:** `compose.yaml` (`media_data`); `config/settings.py` (`MEDIA_ROOT`, `AI_*`); `boards/models.py` (`CardEmbedding`, file fields); `boards/services/embedding_service.py`; `boards/services/semantic_search_service.py`.


## Technology Stack

| Technology | Architectural responsibility |
|---|---|
| Python 3.12, Django, Django REST Framework | Modular backend, HTTP routing, serializers, authentication, permissions, and API responses. |
| PostgreSQL 16 | Durable relational system of record, transactions, constraints, OTP records, and JWT blacklist state. |
| Redis 7 | Celery broker/results and recent-item sorted sets; a separate Redis service holds disposable bounded response-cache data. |
| Celery and Celery Beat | Background worker execution and periodic task publication. |
| Docker Compose | Local development topology, migration job, database, Redis services, worker, Beat, and media volume. |
| SMS.IR | Synchronous OTP delivery provider. |
| OpenAI-compatible embeddings API | Card and semantic-query vector generation. |
| Django local media storage | File bytes in the Compose `media_data` volume. |

## Architecture Summary

The repository implements a single Django REST backend with domain apps and shared relational persistence. External clients call its API; PostgreSQL holds durable product and token state; Redis supports task delivery, recent-item lookup, and disposable caching; Celery handles selected asynchronous and scheduled work; local media storage and external SMS/embedding providers cover files and integrations. The context, container, and component diagrams document these boundaries, while the decisions section records implementation-backed choices and clearly labels unrecorded alternatives as inferred.
