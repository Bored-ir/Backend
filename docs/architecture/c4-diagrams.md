# KarBoard C4 architecture

## System overview

KarBoard is a Django REST backend for workspaces, collaborative boards, cards, sprint tracking, retrospectives, and board membership. The same backend supports phone-based account registration, JWT authentication, invitations, notifications, file uploads, and semantic card search. This document models the backend implementation in this repository and the separate KarBoard web frontend (`Bored-ir/Frontend`, a React 19 + Vite + TypeScript SPA); production topology beyond Compose is not assumed.

The main human actors are board owners, board admins, observers/members, authenticated nonmembers reading selected public-board data, and site operators using Django admin/deployment tools. The external providers found in settings and code are SMS.IR for OTP delivery and an OpenAI-compatible embedding API for card/query embeddings.

## C4 level 1: system context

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

KarBoard's system boundary is the backend API and its configured runtime. The web frontend is a separate deployable repository (`Bored-ir/Frontend`) that talks to the API over the documented HTTP contract (JSON/multipart requests, Bearer access JWT in memory, refresh JWT in an HttpOnly cookie). Public-board access applies only to routes whose backend checks allow it; it does not bypass member checks for every feature. Django `is_staff`/`is_superuser` are account flags used for site administration and are separate from board-scoped roles.

## C4 level 2: container diagram

In C4, a container is an independently running application or data store; it need not be a Docker container. The diagram distinguishes actual Compose processes and stores from external clients and providers.

```mermaid
flowchart LR
    browser[KarBoard web frontend<br/>React 19 + Vite + TypeScript SPA<br/>separate repo: Bored-ir/Frontend]
    api[Django REST API<br/>Python 3.12, Django, DRF<br/>Compose: web; dev runserver + debugpy]
    migrate[Migration job<br/>Django manage.py migrate --noinput]
    db[(PostgreSQL 16<br/>authoritative relational data)]
    broker[(Redis 7<br/>Celery broker DB 0, results DB 1<br/>and recent-item sets DB 0)]
    cache[(Redis 7<br/>bounded JSON response cache<br/>allkeys-lru; no persistence)]
    worker[Celery worker<br/>boards.tasks]
    beat[Celery Beat<br/>periodic task publisher]
    media[(Docker media_data volume<br/>Django local file storage at /app/media)]
    sms[SMS.IR provider]
    ai[OpenAI-compatible embedding API]

    browser -->|"HTTP(S) REST, JSON/multipart, Bearer JWT and refresh cookie"| api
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
| KarBoard web frontend | Separate React 19 + Vite + TypeScript SPA (`Bored-ir/Frontend`). Calls the API with JSON or multipart requests, sends a Bearer access JWT from memory, and sends the HttpOnly refresh cookie (`credentials: include`). Not part of this Compose stack. |
| Django REST API (`web`) | Django and DRF routes, validation, authentication, permission checks, domain operations, and response construction. The supplied Compose command is Django's development `runserver` under `debugpy`, exposed on port 8000; no separate production WSGI/ASGI server or reverse proxy is configured. |
| Migration job (`migrate`) | Runs `manage.py migrate --noinput` before API/worker startup after PostgreSQL is healthy. |
| PostgreSQL | System of record for users, OTPs, boards, memberships, invitations, notifications, cards, retrospectives, burndown data, and SimpleJWT blacklist records. Django connects through its configured database URL. |
| Celery Redis (`redis`) | Broker on Redis DB 0 and result backend on DB 1. `RecentService` also stores board/workspace IDs as sorted sets in DB 0. Compose configures no persistence volume for this service. |
| Cache Redis (`redis-cache`) | Separate `burndown` Django cache alias used by board, retrospective, and burndown cache wrappers. Compose limits Redis maxmemory to 64 MB with `allkeys-lru`, disables persistence, and sets a 96 MB container limit. |
| Celery worker (`celery`) | Executes discovered `boards.tasks`, including sprint advancement, reminder delivery, notification cleanup, and card embedding work; reads/writes PostgreSQL and calls the embedding API for card embeddings. |
| Celery Beat (`celery-beat`) | Publishes periodic task messages to the Celery broker; configured schedules include sprint advancement and reminder delivery every minute and notification cleanup daily. |
| Media volume (`media_data`) | Local Docker volume mounted at `/app/media` for avatars, resumes, attachments, and board backgrounds. The database stores file paths/metadata, not file bytes. No object-storage service or CDN is defined. |
| SMS.IR | External provider called synchronously by the API when registration, password-recovery, or password-change OTP delivery is requested. |
| Embedding API | External OpenAI-compatible HTTP API; card embedding generation is dispatched to a worker after card commit, while semantic-query embedding is requested synchronously by the API. |

There is no frontend container, reverse proxy, or cloud file store in `compose.yaml`; the web frontend is a separate repository and deployable. Celery and the cache use distinct Redis services so cache eviction does not consume broker messages. Redis used for recent items shares the broker service. Compose exposes a development topology; deployment overrides are outside the repository's evidence.

## C4 level 3: backend component diagram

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

## How the C4 levels fit

Level 1 identifies who and which external services interact with the KarBoard backend. Level 2 expands that system into the API, database, Redis roles, Celery processes, and media store actually configured by the repository. Level 3 shows the major Django app and cross-cutting component dependencies inside the API. The web frontend appears as an external dependency at every level because it is a separate repository and deployable.
