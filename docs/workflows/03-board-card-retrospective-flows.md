# Boards, cards, and retrospectives

## Workspace and board creation

An authenticated user creates a workspace at `POST /api/boards/workspaces/`; the view stores the current user as owner. A board is then created at `POST /api/boards/create/` with `workspace_id` and `name`. The strict serializer rejects unknown fields, and `BoardService.create_board()` verifies workspace ownership inside a transaction. Owner, sprint-one start, current sprint number, and archive state are set by backend logic. A `board.created` activity is written. The board starts private unless `is_public` is supplied.

Workspace list visibility is broader than workspace ownership: it includes workspaces containing boards owned by or joined by the user. Workspace updates and deletion remain owner-only; deletion conflicts while any board remains. Board collection `GET /api/boards/` returns owned boards only, while `GET /api/boards/{id}/` accepts owner, member, or authenticated public-board viewer.

## Board/list/card request paths

```mermaid
flowchart TD
    client[Authenticated client]
    route[DRF route and input serializer]
    access{Resource access check}
    service[Board or list service]
    db[(PostgreSQL)]
    cache[(Cache Redis)]
    activity[Activity rows]
    task[Embedding task after commit]
    ai[Embedding provider]

    client --> route --> access
    access -->|denied| err[403 / 404 / 400]
    access -->|read| cache
    cache -->|hit| response[Serialized response]
    cache -->|miss| service --> db --> response
    access -->|write| service --> db
    db --> activity
    db -->|card title or description changed| task --> ai
    db -->|commit| invalidate[Scoped cache invalidation]
```

The diagram describes representative paths; not every view uses a service or the shared response cache. `BoardListService` supports board list reads with active cards, filters, text search, status/progress calculations, and transactional list/card-order operations. A response contains every non-archived list in position order, including lists with zero matching cards. Regular text search is a case-insensitive substring match over card title and description; optional priority, case-insensitive label name, and story-point filters combine with that search. Cards are excluded if either the card or its list is archived. Filter options report priorities and story points present on active cards, but labels are listed from all board labels.

The status endpoint calculates the sprint from the fixed sprint-one start and duration unless a positive `sprint_number` is supplied. Whole-board and sprint progress count active cards only; selected-sprint capacity is based on its active card count. A null capacity means unlimited, while capacity zero produces a null percentage. Its calculated current sprint can differ temporarily from `Board.current_sprint_number` until the periodic synchronization task updates the stored field.

Public nonmembers can read views that use the shared public-aware access helper. The filter-options and status OpenAPI descriptions say owner/member, but the service helper used by those endpoints also permits public boards. Only owner/admin may create/update/delete lists. The card view helpers reject mutations for public-board nonmembers. Board membership, rather than admin status, is sufficient for some card writes; specific subresources impose tighter checks.

Card creation locks the board and target list, reads ordered cards, allocates a unique board-wide card number, applies requested/default position, and assigns the current sprint when no truthy sprint number is supplied. Position changes and cross-list moves lock involved rows and rewrite ordering. Card updates capture old/new field values for activity records. Database uniqueness on `(board, card_number)` is the final uniqueness constraint.

Card positions are zero-based within a list. Create defaults to append and accepts insertion positions from zero through the current list length. Moving a card to another list appends by default; an explicit target position inserts it and shifts the other cards. Same-list position updates remove the card from its old slot before validating/inserting the requested slot. Card create and update lock the board and affected list/card rows in a transaction, then rewrite positions with `bulk_update`; cards are ordered by `(position, id)` when read. The standalone `GET /cards/` endpoint returns cards ordered by model defaults and can filter by a board list and/or `assigned_to_me=true`; unlike the Kanban list service, this endpoint does not exclude archived cards. A `list_id` must belong to the selected board, but that validation does not require the list to be active.

`PATCH` changes only supplied card fields; omission preserves them. `PUT` is non-partial, but several serializer fields have defaults, so omitted values can reset: assignees and labels default to empty lists, priority to medium, description to empty text, story points and due date to null, and archive/completion flags to false. `board_list_id` and `title` remain required; sprint number and position have no reset default in the update path. The server owns card number, creator, and `completed_at`; checklist data is managed separately. Completion is independent of list position. On completion, `completed_at` is set to now unless it already has a value; reopening clears it. An explicit empty `assignee_ids` clears assignments, while omission on PATCH preserves them. Each actual changed field produces a card activity and a corresponding board activity; moving lists is recorded as `card.moved`, while pure position changes are deliberately omitted from the activity feed. Reordering neighboring cards does not create separate activity entries for those cards.

`is_archived=true` is a reversible state change and keeps the card row and its related data. `DELETE /cards/{id}/` hard-deletes the card after writing a delete activity; related comments, attachments, checklists, reminders, and embeddings follow their foreign-key delete behavior. Card activity rows survive because their card link is nullable `SET_NULL` and they retain `card_identifier`. Deleting a list is also a hard delete and explicitly deletes every card under it first; the list feed entry records the list name and card count. Attachment file deletion is deferred until transaction commit by the model signal.

Activity is stored in both `BoardActivity` and `CardActivity` for `log_card_event` calls. The board activity API is membership-only, newest-first, and accepts `limit` 1–100 plus nonnegative `offset` (defaults 50/0); it returns total count and a page. Activity descriptions are derived from action/details at serialization time, and member display names for member-targeted board events are resolved from current user rows. Some activity links survive hard deletion with identifier snapshots, but the activity feed endpoint filters through the live board foreign key, so a deleted board's retained activity rows are not reachable through that board route.

There is no dedicated card-activity read route in `boards/urls.py`; card activity rows are exposed through the board JSON export for members and owners. The board activity feed is a separate route and does not return card activity records as nested card history.

The JSON export includes all lists (including archived lists) and all cards, including archived cards, but groups sprinted cards only within the requested range and puts null-sprint cards in a separate `unassigned_cards` section. It includes card labels, assignees, attachment metadata, checklist items, visible comments (soft-deleted comments are omitted), and card activities for owners/members. A public nonmember may export the board but receives no card activities. The export does not include attachment bytes, board-level activity rows, or embedding vectors. The generated document declares `format_version: 1` and uses Django's JSON encoder for dates/times.

Card title/description changes trigger asynchronous embedding generation after commit. Other card updates do not request new embeddings. Embedding creation sends title and description to the configured provider and stores vector data plus source snapshots and model name in `CardEmbedding` JSON. Existing embeddings from another configured model are ignored until regenerated. Semantic search takes a nonempty query, requests its embedding synchronously, loads nonarchived cards' matching-model embeddings for the board and priority/label/story-point filters, computes cosine similarity in Python, and ranks ties by card ID. The default minimum similarity is 0; the default result fraction is 50%, and the selected count is `int(match_count * fraction)` (floor), so fewer than two matches can produce an empty result at the default. Malformed or dimension-mismatched vectors are skipped. Result percentage and minimum similarity can be supplied as Django settings, with invalid configured values falling back to defaults. If the embedding provider is unavailable or returns an invalid query vector, the search service raises a 503 API exception.

## Public-board boundary

Public means authenticated nonmembers can read selected board and card/list data. It does not grant writes. `_board_access()` rejects non-GET requests on a public board for nonmembers. Other views have independent checks: member listing, activities, burndown, retrospectives, and reminder configuration require membership/ownership. A public board export is allowed through accessible-board logic, but excludes card activity for a nonmember. The route-specific checks are summarized in the [permission guide](../architecture/07-users-roles-and-permissions.md).

## Card comments, attachments, checklists, and reminders

- **Comments:** content is stored and returned as raw Markdown text; the API does not render HTML. Comment author can update/delete their comment; a board admin may moderate another user's comment. Comment creation and modification produce activity/notification side effects via view logic/signals.
- **Attachments:** upload uses multipart repeated `files`, accepts between 1 and 10 files, caps each file at 10 MB and request aggregate at 50 MB. Metadata records original name, content type, size, uploader, and timestamp. Bytes are written using Django storage; downloads use an authenticated endpoint. The uploader or board admin may delete. File cleanup after record deletion is scheduled with `transaction.on_commit` in board signals.
- **Checklists:** checklist and item collection writes generally require editable board access. A completion-only item update is allowed through a less restrictive membership path; inspect `checklist_item_detail` for the difference between completion fields and other item changes. Checklist progress and task timing fields on cards are computed in serializers.
- **Reminders:** only a card assignee can manage their own reminder. Card must have a future due date and be neither completed nor archived. Per-user defaults are `one day before` and enabled. A custom disabled reminder takes precedence over a default reminder. The periodic Celery task sends eligible reminders as in-app notifications and marks them sent; assignment/due-date/completion/archive changes can synchronize or cancel reminders through signals.

For the global preference and notification lifecycle—including how changing the global switch reconciles existing per-card rows—see [notifications and reminders](05-notifications-and-reminders.md).

## Retrospective lifecycle

An owner/admin creates a retrospective for the current sprint by default. The model is unique by board and sprint; the service derives its date from the board's fixed sprint-one start. The create serializer accepts a supplied sprint number of zero even though the default is the board's positive current sprint; the field is `PositiveIntegerField`, so zero is representable by the database. Admins may set list managers, but each manager must be an owner/member of that board. Admins can view unpublished retrospectives; other board members, including list managers, see only published retrospectives. `is_visible` controls publication and `is_editable` controls member write access after publication; administrators can still manage the retrospective when it is hidden or marked read-only.

The retrospective update serializer exposes more than the endpoint summary suggests: admins may update sprint number/date, title, summary, visibility, editability, and list-manager IDs. The board and creator are read-only. A list manager is an additional retrospective-scoped capability, not a board role: while the retrospective is editable, a manager can create, rename, or delete lists and reorder entries. Only admins can change retrospective settings or review entries.

A member entry is accepted only in a visible, editable retrospective and begins pending; admin-authored entries are accepted immediately. Creating a list requires `initial_comment` and creates its first entry in the same database transaction. For an admin that entry is accepted and published immediately; for a list manager it is pending. Entries expose no edit route; an author can delete their own entry, including when it is anonymous. The delete handler checks board membership and authorship but does not require the retrospective to remain visible/editable.

Admin review may accept or reject an entry. Acceptance records the reviewing admin and current publication time and makes it visible; rejection clears publisher/time and hides it. Re-acceptance records a new publisher/time. Only accepted entries can be explicitly toggled visible; admins can do this even when the retrospective is read-only. Members may delete their own entries and react to accepted visible entries while the retrospective remains editable. A reaction is unique per member/entry; POST creates or replaces that member's like/dislike, DELETE removes it. Admins may react to accepted hidden entries because they can view them, while members cannot.

Entry serialization hides `created_by` for anonymous entries, but the author can still see `can_delete=true`; anonymity does not hide a later `published_by` moderator. All viewers receive aggregate like/dislike counts and their own `my_reaction`. Only admins receive the identities in `reaction_users`; members get empty identity lists. List managers see accepted visible entries plus their own pending entries, but their reorder submission must include exactly every accepted visible entry once. The server keeps pending entries outside that submitted order and places them after the visible entries; they are not reorderable by the manager. Admin reorder covers all entries in the list, including pending/rejected entries.

Retrospective GET responses are cached with user and admin state included in parameters; writes invalidate the board's retrospective cache namespace after transaction commit. Entry response fields and anonymous display behavior are produced by serializers, not by a separate frontend policy.
