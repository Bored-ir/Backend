# API surface inventory

This inventory is derived from `config/urls.py` and the app URL modules. Unless listed as public below, API routes inherit `IsAuthenticated` and `LoggingJWTAuthentication` from `REST_FRAMEWORK`. Public means the view explicitly opts into `AllowAny`, or disables authentication for token cookie handling. Authentication does not imply permission to a particular board; each feature checks its own resource access.

## Accounts (`/api/accounts/`)

| Method | Route | Purpose / notable behavior |
|---|---|---|
| POST | `register/` | Public. Verify registration OTP and password fields, then create account. |
| POST | `send-otp/` | Public. Validate CAPTCHA and request registration OTP SMS. |
| POST | `login/` | Public. Phone/password login; access JWT in JSON, refresh cookie set. |
| POST | `logout/` | Public; cookie-based refresh blacklist attempt, then cookie deletion. |
| POST | `refresh/` | Public; reads refresh cookie and rotates token when valid. |
| GET | `profile/` | Current user's profile. |
| PATCH | `profile/update/` | Update profile/user details allowed by serializer. |
| PATCH | `profile/template/` | Update theme settings. |
| GET | `profile/members/{user_id}/` | Member profile as allowed by view's board relationship checks. |
| GET | `profile/members/{user_id}/avatar/` | Retrieve another member's avatar through the member-profile route. |
| GET | `profile/members/{user_id}/resume/` | Retrieve another member's resume through the member-profile route. |
| PUT, DELETE | `profile/avatar/` | Upload/remove the current user's avatar. |
| GET | `profile/avatar/file/` | Retrieve current user's avatar file. |
| PUT, DELETE | `profile/resume/` | Upload/remove the current user's resume. |
| GET | `profile/resume/file/` | Retrieve current user's resume file. |
| POST | `password/forgot/` | Public. Validate CAPTCHA and request forgot-password OTP for an existing phone; 503 when the CAPTCHA provider is unavailable. |
| POST | `password/verify-otp/` | Public. Verify forgot-password OTP. |
| POST | `password/reset/` | Public. Set password using a recently verified OTP. |
| POST | `change-password/request-otp/` | Authenticated; see likely `phone`/`phone_number` mismatch in the [auth workflow](../workflows/01-authentication-flow.md). |
| GET | `captcha/` | CAPTCHA generation endpoint. |

`/api/token/verify/` is a separate public POST route. `/captcha/` also includes the `django-simple-captcha` package routes. The project also exposes `/api/schema/`, `/api/docs/`, `/api/redoc/`, and `/api/health/`.

## Boards, workspaces, cards (`/api/boards/`)

| Method | Route | Purpose / access note |
|---|---|---|
| GET | `` (collection) | List boards owned by the current user; does not list all accessible boards. |
| POST | `create/` | Create board in an owned workspace. |
| GET | `{board_id}/` | Read owned, member, or public board; touches recent-board state. |
| PATCH | `{board_id}/update/` | Board settings; owner/admin with owner-only field limits. |
| PATCH | `{board_id}/visibility/` | Change public/private setting; owner-only in service/view logic. |
| DELETE | `{board_id}/delete/` | Delete board; owner-only service operation. |
| GET, PUT, DELETE | `{board_id}/background/` | Read/upload/remove board background; upload accepts image types and size limits from serializer. |
| GET | `avatar-colors/` | Read available board avatar palette. |
| GET | `{board_id}/members/` | Read owner and members with role/profile/avatar color data. |
| GET | `{board_id}/cards/` | Read cards, including archived cards; optional board-scoped `list_id` and `assigned_to_me=true`. |
| POST | `{board_id}/cards/` | Create card; assigns next board card number, position, and default current sprint. |
| GET, PATCH, PUT, DELETE | `cards/{card_id}/` | Read/update/delete card; card writes are blocked for public nonmembers, with membership checks at board access helper. |
| GET, POST | `{board_id}/lists/` | Read active lists/cards with text or semantic search and filters, or create list. |
| PUT, PATCH, DELETE | `{board_id}/lists/{list_id}/` | Update or delete list; update changes only name/position; service enforces owner/admin. |
| GET | `{board_id}/filters/` | Existing priorities, labels, story points for active cards. |
| GET | `{board_id}/status/` | Whole-board and selected-sprint progress, sprint timing/capacity, and selected-sprint cards. |
| GET | `dashboard/` | Boards owned by or joined by the user, grouped by workspace; supports `search` and `access=all|manageable`. |
| GET | `recent/` | Recent boards and workspaces from Redis, filtered again against current database access. |
| GET, POST | `workspaces/` | List/search/sort workspaces visible through ownership or accessible boards, or create one. |
| GET, PATCH, DELETE | `workspaces/{workspace_id}/` | Read workspace if visible; update/delete requires owner; delete only when empty (409 otherwise). |
| GET | `workspaces/{workspace_id}/sidebar/` | Workspace sidebar boards; owners see all, other users see only boards they own or joined. |
| GET | `{board_id}/activities/` | Paginated board activity; owner/member only, including on public board. |
| GET | `{board_id}/export/json/` | Download format-versioned JSON snapshot; requires both sprint-range endpoints or neither. Public nonmember export omits card activity. |
| GET, POST | `cards/{card_id}/comments/` | Read/add raw Markdown comment text for accessible card. |
| PATCH, DELETE | `comments/{comment_id}/` | Edit/delete own comment; admin can moderate/remove another user's comment. |
| GET, POST | `cards/{card_id}/attachments/` | List or upload repeated `files`; multi-part, 1–10 files, each up to 10 MB, request up to 50 MB. |
| GET | `attachments/{attachment_id}/download/` | Authenticated file download for accessible card. |
| DELETE | `attachments/{attachment_id}/` | Delete own upload or admin-managed attachment. |
| GET, POST | `{board_id}/card-labels/` | List or create labels; create owner/admin-only. |
| PATCH, DELETE | `{board_id}/card-labels/{label_id}/` | Update/delete labels; owner/admin-only. |
| GET, POST | `cards/{card_id}/checklists/` | Read or create checklist; create is restricted to editable board users. |
| PATCH, DELETE | `checklists/{checklist_id}/` | Rename/delete checklist; editable board required. |
| GET, POST | `checklists/{checklist_id}/items/` | Read/add checklist item; add requires editable access. |
| GET, PATCH, DELETE | `checklist-items/{item_id}/` | Read/update/delete; completion has a member-capable path, other changes/deletion are more restricted. |
| GET, PUT | `notification-preferences/` | Read/update user's default reminder days and global enable switch; PUT also reconciles reminders on existing assigned cards. |
| GET, PUT, DELETE | `cards/{card_id}/reminder/` | Assigned user configures per-card reminder. Card must be active with future due date. |

## Invitations, membership, notifications (`/api/boards/`)

| Method | Route | Purpose |
|---|---|---|
| POST | `{board_id}/invitations/` | Invite existing account by phone; owner/admin; creates notification. |
| POST | `{board_id}/invite-link/` | Generate seven-day bearer invite link; owner/admin. |
| POST | `invitations/{invitation_id}/accept/` | Invitee accepts addressed phone invitation. |
| POST | `invitations/{invitation_id}/reject/` | Invitee rejects addressed phone invitation. |
| POST | `invite-links/{token}/accept/` | Authenticated holder accepts bearer link. |
| PATCH | `{board_id}/members/{member_id}/role/` | Update member role; owner/admin manage board, owner exclusively changes admin role; real changes notify the member. |
| DELETE | `{board_id}/members/{member_id}/` | Remove member; owner/admin; owner cannot be removed; also unassigns them from board cards. |
| DELETE | `{board_id}/members/leave/` | Current member leaves and is unassigned from board cards; owner cannot leave. |
| GET | `notifications/` | Read own notifications, optional `type` filter. |
| POST | `notifications/{notification_id}/read/` | Mark own notification read. |

There is no invitation cancellation or invitation-detail route in the current URL table.

### Dashboard, workspace, and recent-item behavior

The dashboard includes boards the user owns and boards where they have a membership. The default `access=all` includes both; `access=manageable` narrows this to owned boards and boards where the user is an admin. Search is a case-insensitive substring match against board name, description, or workspace name. Results are ordered by workspace name and then board update time, and grouped by workspace. The reported people count adds the owner to the membership count only when the owner does not already have a membership row.

The board collection endpoint is narrower than the dashboard: it lists boards owned by the caller. A user can see workspaces they own, or workspaces containing boards they own or have joined. Workspace search matches name and description; sorting supports newest workspace first (`recent`, the default) or most accessible boards first (`most_board`). The sidebar has a separate rule: a workspace owner sees every board in that workspace, while other users see only boards they own or joined. If a non-owner has no accessible boards there, the endpoint returns not found.

Opening a board and reading a workspace detail updates that user's recent history. Redis stores up to 20 IDs per user and item kind in sorted sets, with Unix timestamps as scores. The recent endpoint checks current board/workspace access before returning each item, so stale IDs do not grant access. These sorted sets use `CELERY_BROKER_URL`; see [background processing and caching](06-background-processing-and-caching.md) for the operational implication.

## Retrospectives (`/api/retrospectives/`)

| Method | Route | Purpose |
|---|---|---|
| GET, POST | `boards/{board_id}/` | List visible retrospectives or create one (admins only). |
| GET, PATCH, DELETE | `{retrospective_id}/` | Read visible retrospective; admin can update sprint metadata, title/summary, visibility/editability, and list managers, or delete. |
| POST | `{retrospective_id}/lists/` | Admin/assigned list manager creates list and initial entry. |
| PATCH, DELETE | `{retrospective_id}/lists/{list_id}/` | Rename/delete list; admin/assigned list manager subject to editability rules. |
| POST | `lists/{list_id}/entries/` | Board member adds entry to visible/editable retrospective; member entries pending, admin entries accepted. |
| POST | `lists/{list_id}/entries/reorder/` | Admin or assigned list manager reorders all entries visible to that role. |
| POST | `entries/{entry_id}/review/` | Admin accepts/rejects entry or toggles visibility of accepted entry. |
| DELETE | `entries/{entry_id}/` | Author deletes their own entry, including anonymous entries; no edit route exists. |
| POST, DELETE | `entries/{entry_id}/reaction/` | Member likes/dislikes accepted visible entry; POST replaces previous reaction. |

## Burndown (`/api/burndown/`)

| Method | Route | Purpose |
|---|---|---|
| GET, POST | `boards/{board_id}/` | Read selected/current sprint summary and entries; POST creates or updates current user's daily entry. |
| PATCH | `boards/{board_id}/access/` | Owner/admin sets sprint state `disabled`, `view_only`, or `editable`. |
| GET | `boards/{board_id}/export.csv` | Export filtered daily entries as CSV; membership required; formula-like text is prefixed to reduce spreadsheet formula execution. |

Query filters include `sprint_number`, `member_id`, `date_from`, and `date_to`; request validation is endpoint-specific. Read the view and serializer for exact response fields and status cases before relying on this summary as an API specification. The generated OpenAPI schema is available at `/api/schema/`.

Burndown endpoints require board owner or membership; public-board visibility alone is insufficient. Each sprint's access state is stored independently and defaults to `editable`. `disabled` blocks non-admin reads and writes, `view_only` permits member reads but blocks member writes, and owner/admin can still read and write either state. POST creates or updates the caller's one report per date and selected sprint; `report_date` must fall within that sprint's local calendar dates. GET returns sprint/card summary, board members, and filtered daily rows; a requested `member_id` must belong to the board. CSV export uses the same access and filters and prefixes formula-leading member/description text with an apostrophe. The API's current rows live in `BurndownDailyEntry`; older chart/day-report model tables remain in the database code but are not read by these views.
