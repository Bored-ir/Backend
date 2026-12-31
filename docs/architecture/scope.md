# KarBoard scope and technology choices

This scope document lists the main components of the KarBoard backend, the technology chosen for each, and the reason for that choice. It summarizes the reasoning captured in the architecture decision records under [`docs/en/architecture/adr/`](../en/architecture/adr/README.md).

## System scope

KarBoard is a Django REST backend for workspaces, collaborative boards, cards, sprints, retrospectives, and board membership, plus phone-based accounts, JWT authentication, invitations, notifications, file uploads, and semantic card search. The frontend is a separate repository (`Bored-ir/Frontend`, React 19 + Vite + TypeScript SPA) that calls the API over HTTP.

## Component and technology matrix

| Component | Technology | Why this choice |
|---|---|---|
| API application | Python 3.12, Django, Django REST Framework | One modular monolith hosts all domain apps (`accounts`, `boards`, `retrospectives`, `burndown`, `core`) with shared models, transactions, and authentication. DRF provides serializers, views, and JWT integration. |
| Domain apps | Django apps + selective service layer | Logical boundaries per domain without the operational cost of separate services. Services hold reusable/domain-heavy rules; some views use the ORM directly. |
| Authentication | SimpleJWT (HS256), 15-minute access token, 7-day rotating refresh token in an HttpOnly cookie, token blacklist app | Stateless access tokens suit REST; the refresh token is kept out of JavaScript via an HttpOnly/Secure/SameSite cookie; rotation and blacklisting enable revocation on logout. |
| Database | PostgreSQL 16 | Relational constraints, foreign keys, transactions, and row locks for accounts, boards, cards, sprints, and token-blacklist state. |
| Background jobs | Celery worker + Celery Beat with a Redis 7 broker | Offloads sprint advancement, reminder delivery, notification cleanup, and card embedding after commit. |
| Cache | Separate Redis 7 instance (`allkeys-lru`, no persistence) | Disposable JSON response cache isolated from the broker so eviction does not drop task messages. |
| Recent items | Redis sorted sets on the broker Redis | Fast per-user recent board/workspace lists. |
| File storage | Django local `FileField` storage on the Docker `media_data` volume | Simple local storage for avatars, resumes, attachments, and board backgrounds; the database stores paths, not bytes. |
| OTP delivery | SMS.IR | External provider for registration, password-recovery, and password-change OTPs. |
| Semantic search | OpenAI-compatible embedding API + JSON embeddings, cosine similarity in Python | Card/query embeddings are stored as JSON and similarity is computed in Python (pgvector is installed but unused). |
| API documentation | drf-spectacular (OpenAPI / Swagger / ReDoc) | Generated API schema and interactive documentation. |
| Containerization | Docker Compose | Reproducible local/dev stack: `web`, `migrate`, `celery`, `celery-beat`, `db`, `redis`, `redis-cache`, `test`. |
| Tests | pytest + pytest-django | Django test integration with coverage in CI (`config.test_settings`). |
| CI | GitHub Actions | Runs the Django test suite in Docker on pull requests and pushes to `develop`. |

## References

- C4 diagrams: [`c4-diagrams.md`](c4-diagrams.md)
- Use case diagram: [`use-case-diagram.md`](use-case-diagram.md)
- Architecture decision records: [`../en/architecture/adr/README.md`](../en/architecture/adr/README.md)
- Database architecture / ERD: [`../en/architecture/05-database-architecture.md`](../en/architecture/05-database-architecture.md)
