# Investigation and documentation progress

English originals are stored in `docs/en/`; matching Persian translations are stored in `docs/fa/`. Both language trees include the technical documentation index, project setup README, load-test README, progress report, architecture guides, ADRs, and workflows.

Last reviewed: 2026-12-17

## Investigation completed

- Repository structure, Django app boundaries, URL inclusion, settings, environment examples, Dockerfiles, Compose services, CI workflow, tests directories, and migrations inventoried.
- Reviewed account, board, retrospective, burndown, and core models; authentication and invitation views/serializers/services; board and retrospective access checks; task dispatch and schedules; cache implementation; AI embedding/search integration; logging middleware.
- Second pass mapped route methods and view functions across all URL modules; traced workspace/board lifecycle, card numbering and ordering, public-board read/write gates, comments/attachments/checklists/reminders, activity/export behavior, retrospective entry moderation/reactions, and cache invalidation signals.
- Third pass traced dashboard grouping and filters, workspace visibility/sorting/sidebar behavior, Redis recent-item reads and writes, profile patch validation, avatar/resume validation and download permissions, runtime environment defaults, CI test coverage areas, and structured logging/redaction.
- Fourth pass traced active-list/card filtering and sprint status calculations, semantic result ranking and rounding, reminder preference reconciliation and notification triggers/retention, burndown access states and CSV filtering, and separated current versus legacy burndown persistence models.
- Fifth pass reviewed board-member role transitions, removal/leave transactions and assignee cleanup, invitation duplicate checks and link-notification behavior, plus acceptance response-time fields.
- Sixth pass traced card position-locking and normalization, archive versus hard-delete paths, activity dual-write/serialization/retention links, and exact board JSON export inclusion/exclusion behavior.
- A follow-up serializer review verified the difference between card PATCH omission and PUT defaults, including assignment/label clearing and completion timestamp transitions.
- Seventh pass traced CAPTCHA single-use behavior, OTP generation/invalidation/attempt rules, registration and password-reset validation order, refresh-token revocation behavior, and the absence of configured DRF throttles.
- The phone validator review corrected the docs: its source check enforces only the `09` prefix and 11-character length, not numeric characters or normalization.
- Eighth pass traced retrospective settings fields, manager-specific visibility/reorder scope, anonymous entry serialization, review transitions, reaction identity privacy, and author deletion behavior.
- Ninth pass traced cache key construction, generation TTLs, JSON serialization and size limits, stampede wait behavior, authorization before cached reads, per-wrapper cache scopes, and on-commit invalidation coverage.
- Searched the KarBoard parent workspace for a frontend source directory or frontend package manifests. None was found. The backend's `FRONTEND_URL` setting and generated invite URL are documented as contracts only.
- Verified there are no Django model-level role groups beyond Django's inherited account flags and board-scoped `BoardMember.Role` values. Retrospective list managers are a per-retrospective assignment, not a global role.

## Documents completed

- [x] `docs/README.md`
- [x] `docs/architecture/01-system-context.md`
- [x] `docs/architecture/02-container-diagram.md`
- [x] `docs/architecture/03-component-diagrams.md`
- [x] `docs/architecture/04-frontend-backend-integration.md`
- [x] `docs/architecture/05-database-architecture.md`
- [x] `docs/architecture/06-background-processing-and-caching.md`
- [x] `docs/architecture/07-users-roles-and-permissions.md`
- [x] `docs/architecture/08-api-surface.md`
- [x] `docs/architecture/09-runtime-tests-and-observability.md`
- [x] `docs/architecture/adr/README.md` and four reconstructed ADRs
- [x] `docs/workflows/01-authentication-flow.md`
- [x] `docs/workflows/02-invitation-acceptance-flow.md`
- [x] `docs/workflows/03-board-card-retrospective-flows.md`
- [x] `docs/workflows/04-profiles-and-file-handling.md`
- [x] `docs/workflows/05-notifications-and-reminders.md`

## Findings and limitations

- Backend implementation is available; frontend implementation is absent from the accessible workspace, so routes, UI states, token storage, interceptors, retry logic, and frontend permission display are unverified.
- Phone invitation acceptance and invite-link acceptance create membership inside an atomic block, then update invitation state and notify the inviter after that block. This leaves a possible partial-commit window. If the membership already exists, the `created=False` branch returns success without changing the invitation state.
- Expiration is applied lazily by invitation accept/reject endpoints. No invitation cancellation endpoint or background invitation-expiry task was found. Invite-link tokens are bearer credentials and are not bound to a recipient.
- The password-change OTP view reads `user.phone`; the custom user model defines `phone_number`. Its handler therefore appears to reject normal custom users as having no registered number. This is a source-level finding, not runtime-tested.
- There is no `GET invitation detail` endpoint in `boards/urls.py`; phone invitation notifications are the recipient-facing discovery surface. The frontend that consumes it is unavailable.
- Email fields, invitation `email`, local file media, generated OpenAPI docs, and SMS/AI integrations are present in varying scope; do not interpret model/config presence as proof of a complete production deployment.
- Compose contains PostgreSQL, a Celery Redis service, and a separate bounded Redis cache service. No reverse proxy, cloud object store, or frontend container is defined in this repository's Compose file.
- `CardEmbedding` stores JSON arrays and cosine similarity is computed in Python. Although `pgvector` is a dependency, the semantic-search implementation explicitly does not use it.
- Public board reads are route-specific and authenticated; the common card helper blocks public nonmember writes, while member/observer write rights vary by card subresource. Lists, labels, checklists, reminders, comments, and attachment deletion have narrower checks that are now called out in the permission guide.
- Board response cache invalidation is wired to model save/delete and selected many-to-many signals; retrospective and burndown invalidation is called from app write paths. The shared Redis cache alias is used by all three service wrappers despite the `burndown` alias name.
- `RecentService` stores at most 20 board/workspace IDs per user and kind as Redis sorted sets, with no expiry, on `CELERY_BROKER_URL` (Compose Redis DB 0). Recent data therefore shares the broker's operational lifecycle and is lost when that non-persistent container is recreated; reads re-check current database access.
- The runtime settings allow all hosts with `ALLOWED_HOSTS = ["*"]`; `.env.example` advertises `ALLOWED_HOSTS` but the settings do not consume it. `DEBUG` defaults to false in settings although the sample environment sets it true. These are deployment facts, not recommendations.
- Profile patch serializers reject unknown keys and empty patches. Avatar content is inspected as an image; resume validation is extension-based in the inspected path. Member profile/file access is conditioned on shared board visibility.
- The database guide now documents deletion policies, soft-state flags, and the major themes in board migration history; exact schema state should still be derived from Django's migration graph and models.
- Default semantic search returns `int(match_count * 0.5)` results after minimum-similarity filtering; this floors the count and can return zero for one match. Embeddings only refresh on card create/title/description changes and are model-name scoped.
- The reminder guide now records notification self-suppression, recipient-scoped inbox reads, 30/90-day cleanup, custom-over-default precedence, global preference reconciliation, and worker eligibility rechecks.
- The current burndown endpoints use `BurndownDailyEntry`; the older `BurndownChart`/`BurndownDayReport` models remain declared but are not used by the current API handler.
- The cache guide now distinguishes cached full board/retrospective API responses from burndown's cached entry rows; burndown summary, member/card data, access state, and current-day values are recalculated per request. It also records that after 100 ms of waiting for a concurrent cache fill, a contender may run its own loader.

## Validation

- Source paths and symbols were checked against the repository during writing; internal documentation links were written relative to their source files. The API inventory now records dashboard/workspace/recent, board-list/search, sprint status, reminder-preference, and burndown access semantics. The cache details were checked against `core/cache_helper.py`, the three wrapper services, and their view/signal call sites.
- Mermaid diagrams were manually reviewed for balanced fences, declared nodes, and valid diagram structure. No dedicated Mermaid validator was found or run.
- No automated test suite was run. The task is documentation-only; no application code, migrations, configuration, or tests were changed.
- Final scope check shows only the new `docs/` tree as untracked; no tracked application files changed. A local Markdown check confirmed all relative links resolve, code fences are paired, and no trailing whitespace remains.

## Continuation checklist

If frontend source is later added to the workspace, trace its routes, API client, token lifecycle, invitation screens, upload handling, and visible permission behavior, then update the integration and workflow documents. Revisit findings above after any backend changes to OTP, invitation transactions, or permission helpers.
