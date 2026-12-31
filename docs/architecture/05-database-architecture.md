# Database architecture

Django uses `accounts.User` as `AUTH_USER_MODEL` and PostgreSQL as the default database. Model declarations are in the app `models.py` files; schema history lives under each app's `migrations/`.

## Simplified Domain ERD

The diagram below is a **simplified domain ERD**: it shows the principal domain entities and their foreign-key relationships, not every table or column. It omits audit/metadata fields, Django's inherited auth tables, and secondary entities such as `CardReminder`, `NotificationPreference`, `CardActivity`/`BoardActivity`, labels, favorites, and sprint/capacity settings; see [Principal entities](#principal-entities) for their descriptions.

Relationship lines use Mermaid `erDiagram` crow's-foot notation and each one corresponds to a real database foreign key: `||--o{` is one-to-many, `||--||` is one-to-one, and `||--o|` is one-to-zero-or-one. `OTP` is intentionally not connected to `USER`: `OTP.destination` is a plain `CharField` holding a phone number, not a foreign key, so OTP rows are matched to accounts by phone string at the application layer.

```mermaid
erDiagram
    USER ||--|| PROFILE : has
    USER ||--o{ WORKSPACE : owns
    WORKSPACE ||--o{ BOARD : contains
    USER ||--o{ BOARD : owns
    BOARD ||--o{ BOARD_MEMBER : has
    USER ||--o{ BOARD_MEMBER : joins
    BOARD ||--o{ BOARD_INVITATION : receives
    USER ||--o{ BOARD_INVITATION : invites
    BOARD ||--o{ BOARD_LIST : contains
    BOARD_LIST ||--o{ CARD : contains
    BOARD ||--o{ CARD : scopes
    CARD ||--o{ COMMENT : has
    CARD ||--o{ CARD_ATTACHMENT : has
    CARD ||--o{ CARD_CHECKLIST : has
    CARD_CHECKLIST ||--o{ CHECKLIST_ITEM : contains
    CARD ||--o| CARD_EMBEDDING : indexed_by
    BOARD ||--o{ NOTIFICATION : references
    USER ||--o{ NOTIFICATION : receives
    BOARD ||--o{ RETROSPECTIVE : reviews
    RETROSPECTIVE ||--o{ RETROSPECTIVE_LIST : groups
    RETROSPECTIVE_LIST ||--o{ RETROSPECTIVE_ENTRY : contains
    RETROSPECTIVE_ENTRY ||--o{ RETROSPECTIVE_REACTION : receives
    BOARD ||--o{ BURNDOWN_DAILY_ENTRY : tracks
    USER ||--o{ BURNDOWN_DAILY_ENTRY : reports
    BOARD ||--o{ BURNDOWN_SPRINT_ACCESS : configures
```

## Principal entities

- **User/Profile/OTP:** `User` removes `username`, has unique phone, optional unique email, verification booleans, and Django auth flags. `Profile` is one-to-one and stores bio, skills, theme, avatar, and resume. A `post_save` signal creates profiles. `OTP` stores destination, code, purpose, expiry, use/verification state, and attempt count; it has no user foreign key.
- **Workspace/Board/BoardMember:** a workspace has an owner; a board belongs to a workspace and has an owner. Membership is board-scoped and unique on `(board, user)`. A board's owner is separate from `BoardMember`; it is not automatically represented by a membership row. A board carries sprint, public/archive, presentation, and upload fields.
- **BoardInvitation/Notification:** invitations link to a board and inviter and may refer to an invited user, phone/email, or a unique SHA-256 token hash. Notifications belong to a recipient and may point to board, invitation, card, and actor.
- **Cards:** each card links both to a `BoardList` and directly to its `Board`; model validation checks that the list belongs to that board. Cards have a unique `(board, card_number)`, many-to-many assignees and labels, optional completion label, sprint/story-point/due fields, and dependent comments, attachments, checklists, reminders, activities, and a one-to-one JSON embedding.
- **Activities:** `CardActivity` and `BoardActivity` use nullable object foreign keys plus durable identifier snapshots. Their nullable links allow the history row to survive deletion of the parent card or board, subject to the configured `SET_NULL` behavior.
- **Retrospective:** unique per `(board, sprint_number)`. It has lists and assigned list managers. Entries carry author/publisher, visibility, anonymity, review status, assignment, and completion state. Reactions are unique per `(entry, user)`.
- **Burndown:** sprint access is unique per `(board, sprint_number)`. The active API reads/writes `BurndownDailyEntry`, unique per `(board, sprint_number, member, report_date)`. Older `BurndownChart` and `BurndownDayReport` models and their uniqueness rules remain in the model/migration history; they are not used by the current API handler.

## Constraints and consistency

The code defines database uniqueness for board memberships, board card numbers, labels per board, done labels per board, invitation token hashes, retrospective per board/sprint, retrospective list names, reactions per entry/user, and burndown rows. Some cross-model invariants (for example card/list board equality and done-label compatibility) are in `Card.clean()` and are not database check constraints. `save()` does not automatically call `full_clean()`, so callers must follow the serializers/services that validate these conditions.

Deletion behavior is part of the domain model. Deleting a workspace cascades to its boards; deleting a board cascades through its lists, cards, memberships, invitations, retrospectives, and burndown data. Board and workspace owners use `PROTECT`, so their accounts cannot be deleted while those records still refer to them. Several authorship links also use `PROTECT`; nullable actors and some attribution links use `SET_NULL`. Card and board activity links are nullable and use `SET_NULL` so activity snapshots can remain after the source object is deleted. File bytes are stored separately by Django storage, so removing a database row does not by itself describe every storage-backend cleanup behavior.

Archival and active-state fields are flags, not automatic database filters. Callers must apply the relevant service/query policy; for example, the sidebar intentionally includes archived boards for the workspace owner, while other board listings have their own access and filtering rules.

Transactions are used for registration OTP state, password reset, board creation/update/delete, invitation and membership work, member removal/leave, retrospective list creation, and other grouped changes. Some operations use `transaction.on_commit` to invalidate cache or enqueue embedding tasks. The invitation acceptance state update is performed after its membership transaction exits; see [invitation workflow](../workflows/02-invitation-acceptance-flow.md).

File fields store paths in PostgreSQL and file bytes in Django's configured storage, which is local media storage in the provided Compose setup. `CardEmbedding.embedding` is a JSON array, not a PostgreSQL vector column. The installed `pgvector` package is not used by semantic search, which computes cosine similarity in Python.

## Migration history

Inspect `accounts/migrations/`, `boards/migrations/`, `retrospectives/migrations/`, and `burndown/migrations/` for historical transitions. The board app has accumulated schema changes for card APIs and numbering, sprint/capacity settings, labels, embeddings, attachments, checklist cardinality, activity retention, reminders, favorites, and workspace features. The repository also has parallel-numbered board migrations and merge migrations; use Django's migration graph rather than treating filenames as a single simple sequence. Compose runs migrations before API/worker startup.
