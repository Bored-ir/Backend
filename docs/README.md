# KarBoard documentation

This documentation describes the implementation present in this backend repository. It is based on Django settings, URL configurations, views, serializers, services, models, migrations, tasks, and Compose configuration. Frontend behavior is verified from the separate KarBoard web frontend repository (`Bored-ir/Frontend`, React 19 + Vite + TypeScript SPA).

## Diagrams and architecture views

- [C4 diagrams](architecture/c4-diagrams.md)
- [Use case diagram](architecture/use-case-diagram.md)
- [Sequence diagrams (notation legend, index, and 9 rendered PNGs)](sequence-diagrams.md)
- [Diagram images (PNG)](diagrams/)
- [Scope and technology choices](architecture/scope.md)
- [Architecture decisions](architecture/architecture-decisions.md)
- [Authentication flow](workflows/authentication-flow.md)
- [Invitation acceptance flow](workflows/invite-acceptance-flow.md)

## Architecture

- [System context](architecture/01-system-context.md) — actors, external providers, and product boundary.
- [Container diagram](architecture/02-container-diagram.md) — executable services and infrastructure in Compose.
- [Component diagrams](architecture/03-component-diagrams.md) — Django application boundaries and request paths.
- [API surface inventory](architecture/08-api-surface.md) — route groups, methods, and contracts discovered in URL modules and views.
- [Runtime, tests, and observability](architecture/09-runtime-tests-and-observability.md) — environment settings, CI/test organization, logging, and operational boundaries.
- [Frontend and backend integration](architecture/04-frontend-backend-integration.md) — verified HTTP, token, cookie, upload, and API contract details, with frontend behavior verified from `Bored-ir/Frontend`.
- [Database architecture](architecture/05-database-architecture.md) — principal models, relationships, and persistence rules.
- [Background processing and caching](architecture/06-background-processing-and-caching.md) — Celery schedules, tasks, Redis responsibilities, and cache failure behavior.
- [Users, roles, and permissions](architecture/07-users-roles-and-permissions.md) — global account flags, board roles, access rules, and permission matrix.
- [Architecture decision records](architecture/adr/README.md) — reconstructed records of choices evidenced in code; these are not claimed to be historical decision documents.

## Workflows

- [Authentication](workflows/01-authentication-flow.md) — CAPTCHA, OTP, registration, login, refresh, logout, and password-reset paths.
- [Invitation acceptance](workflows/02-invitation-acceptance-flow.md) — phone invitations and bearer invite links, including observable edge cases.
- [Boards, cards, and retrospectives](workflows/03-board-card-retrospective-flows.md) — domain operations, permission gates, and read/write behavior.
- [Profiles and file handling](workflows/04-profiles-and-file-handling.md) — profile updates, avatar/resume validation, access, and storage behavior.
- [Notifications and reminders](workflows/05-notifications-and-reminders.md) — notification ownership/retention, global defaults, per-card overrides, and scheduled delivery.

## Evidence and status

See [PROGRESS.md](PROGRESS.md) for investigation coverage, known gaps, and documentation validation. “Implemented” describes behavior confirmed in source. “Unverified” means the corresponding deployment implementation is not present here. Source links are repository-relative paths and point to the code that should be checked when behavior changes.
