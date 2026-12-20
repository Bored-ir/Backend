# Invitation and acceptance workflow

## Invitation overview

An invitation connects a `Board` to its inviter and, for phone invitations, an existing `User`; an invite-link invitation instead stores a SHA-256 hash of a bearer token until it is accepted. `BoardMember` is a separate `(board, user)` relationship with a database uniqueness constraint. The board owner is stored on `Board.owner`, not necessarily as a membership row. Newly created invitees join as `observer` (display label “Member”).

The backend authenticates all invitation and notification endpoints with JWT. Only the board owner or a member with the board-scoped `admin` role can invite. The backend owns permission and lifecycle checks. No frontend source is present in the repository or accessible KarBoard parent tree, so route handling, notification UI, delivery of invite links, client retries, and result/error presentation are unverified.

## Invitation creation

### Invite an existing account by phone

`POST /api/boards/{board_id}/invitations/` requires an authenticated owner/admin. The view first looks up the board and checks permission (404 missing board, 403 insufficient role). `PhoneInvitationCreateSerializer` requires `phone_number` matching `^09\d{9}$` and maximum length 11; unlike the registration validator, this does require nine digits after `09`. It then looks up an existing account by exact phone. Unknown account returns 404, self-invitation 400, existing membership 409, and an already-pending phone invitation for the same board/user 409.

On success, one database transaction inserts a seven-day pending `BoardInvitation` and an in-app `Notification` for the invitee. The response is 201 `{invitation_id, status}`. Notification delivery here is a PostgreSQL row; this path does not call email, SMS, push, or an external notification provider. The membership and pending-duplicate checks happen before the creation transaction and there is no database uniqueness constraint for pending invitations, so simultaneous duplicate requests can race.

### Create a bearer invite link

`POST /api/boards/{board_id}/invite-link/` uses the same authenticated owner/admin check and has no request body. The server generates a random URL-safe token, stores only its SHA-256 digest in a pending `BoardInvitation`, sets expiry to seven days, and returns 201 `{url, expires_at}`. The URL is constructed as `${FRONTEND_URL}/invite/{token}`. Creating a link does not create a notification or assign the invitation to a specific user. Possession of the token plus an authenticated account is sufficient for acceptance. The client/UI distribution of the returned URL is not verified.

```mermaid
sequenceDiagram
    actor Owner as Board owner or admin
    participant Frontend as Frontend / HTTP client (source unavailable)
    participant API as Django API
    participant DB as PostgreSQL

    Owner->>Frontend: Enter existing user's phone
    Frontend->>API: POST /api/boards/{board_id}/invitations/ {phone_number}
    API->>DB: Load board and check owner/admin
    alt Board missing or insufficient permission
        API-->>Frontend: 404 board not found / 403 forbidden
    else Authorized
        API->>API: Validate phone_number format
        API->>DB: Look up existing User by exact phone
        alt Invalid phone, unknown account, self-invite, member or pending duplicate
            API-->>Frontend: 400 / 404 / 400 / 409
        else Invite allowed
            API->>DB: Transaction: insert 7-day pending invitation and inbox notification
            DB-->>API: Commit
            API-->>Frontend: 201 {invitation_id,status}
            Frontend-->>Owner: Show result (client behavior unverified)
        end
    end
```

## Invitation retrieval

There is no `GET invitation detail` endpoint. A phone invitee retrieves the invitation identifier through `GET /api/boards/notifications/?type=board_invitation`. The endpoint filters notifications by `recipient=request.user`, optionally filters notification type, and returns serialized fields including `invitation_id`, board information, actor, and timestamps. A notification owned by another user cannot be read through this list.

For an invite link, the owner receives the URL from the creation response. The token is not retrieved from a later detail endpoint; only its hash is persisted. How the owner sends the URL and how the frontend route displays it are outside verified backend behavior. To accept, the authenticated client posts the token to the API endpoint described below.

```mermaid
sequenceDiagram
    actor Invitee as Invited user
    participant Frontend as Frontend / HTTP client (source unavailable)
    participant API as Django API
    participant DB as PostgreSQL

    Invitee->>Frontend: Open invitation inbox
    Frontend->>API: GET /api/boards/notifications/?type=board_invitation
    API->>DB: Select notifications where recipient=current authenticated user
    DB-->>API: Notification rows including invitation_id
    API-->>Frontend: 200 serialized notification list
    Frontend-->>Invitee: Present invitation action (UI unverified)
```

## Invitation acceptance

### Phone invitation

The client submits `POST /api/boards/invitations/{invitation_id}/accept/` with no body and a Bearer access JWT. Inside a transaction, the API locks a row matching the identifier, `invited_user=request.user`, `token_hash IS NULL`, and `status=pending`. A missing row, wrong recipient, already answered invitation, cancelled invitation, or non-phone token invitation all return 404. An expired invitation is marked `expired` and returns 410; this expiry check is lazy and does not set `responded_at`.

For a valid pending invite, `get_or_create_board_member` locks the board, creates an observer membership when absent, and chooses an available avatar color when possible. The `(board,user)` database unique constraint is the final duplicate guard. After the membership transaction commits, if membership was newly created, the view logs a board activity, marks the invitation accepted with `responded_at`, and creates an acceptance notification for the inviter. It then returns 200 `{detail: "Invitation accepted."}`. The response does not include `board_id` for phone acceptance.

If the user was already a member, the helper returns `created=False`; the handler skips status update and notification but still returns 200. Thus the invitation can remain pending even though the response says it was accepted. The backend does not explicitly reject this case or repair the invitation status.

### Invite-link acceptance

The authenticated client posts `POST /api/boards/invite-links/{token}/accept/` with no body. The API hashes the supplied token and locks a pending invitation with that digest. Invalid, already accepted, or otherwise non-pending tokens return 404. Expired links are marked `expired` and return 410. A valid link creates an observer membership through the same board-locking helper. It is not bound to a recipient: any authenticated holder can accept it. If membership is newly created, the API associates the current user with the invitation, sets `accepted` and `responded_at`, logs activity, and notifies the inviter; success is 200 `{detail, board_id}`. As with phone acceptance, an existing membership makes `created=False`, causing the handler to return success without consuming the invitation.

The membership creation runs in an atomic block with the locked invitation, but the accepted status, activity, and notification are handled after that block. Therefore membership can commit even if later work fails. More precisely: if activity logging or invitation update fails, membership may be committed while the invite remains pending; if notification creation fails after invitation save, membership and accepted status may be committed without the inviter notification. This is a real partial-completion window, not a single atomic lifecycle transaction.

```mermaid
sequenceDiagram
    actor Invitee as Authenticated invitee
    participant Frontend as Frontend / HTTP client (source unavailable)
    participant API as Django API
    participant Invite as Invitation/member helper
    participant DB as PostgreSQL

    Invitee->>Frontend: Choose accept from inbox or open invite-link route
    alt Phone invitation
        Frontend->>API: POST /api/boards/invitations/{invitation_id}/accept/
        API->>Invite: Find pending phone invitation for current user
    else Bearer invite link
        Frontend->>API: POST /api/boards/invite-links/{token}/accept/
        API->>API: SHA-256 hash token
        API->>Invite: Find pending invitation by token hash
    end
    Invite->>DB: SELECT invitation FOR UPDATE; validate recipient/type/status
    alt No matching pending invitation
        API-->>Frontend: 404 not found, wrong recipient, used or invalid token
    else Invitation expired
        Invite->>DB: Set status=expired
        API-->>Frontend: 410 expired
    else Valid pending invitation
        Invite->>DB: Lock board; get or create unique observer membership
        DB-->>Invite: Membership and created flag
        Invite-->>API: Commit membership transaction
        alt Membership newly created
            API->>DB: Log board activity
            API->>DB: Set invitation accepted/responded_at (and invited_user for link)
            API->>DB: Insert inviter notification
            API-->>Frontend: 200 success (link response also includes board_id)
        else Membership already exists
            Note over API,DB: Invitation status is not updated in this branch
            API-->>Frontend: 200 success while invitation may remain pending
        end
    end
```

## Lifecycle alternatives and error cases

| Case | Observed behavior |
|---|---|
| Invitation not found / wrong identifier | Accept/reject lookup returns 404. Board missing at creation returns 404. |
| Phone invitation addressed to another user | Filter includes the authenticated recipient; response is 404, so the route does not disclose that invite to the wrong user. |
| Invalid/used invite-link token | Hashed-token lookup for `pending` returns no row; response is 404. |
| Expired phone invitation or invite link | Checked on accept/reject; status is changed to `expired` and response is 410. No scheduled invitation-expiry task was found. |
| Already accepted/rejected/cancelled invitation | It is no longer `pending`, so accept/reject lookup returns 404. |
| Already existing membership | Acceptance returns 200 but, because `created=False`, does not update invitation status or notify the inviter. |
| Unauthenticated user | Global JWT authentication and `IsAuthenticated` return 401 before the invitation handler. A link token alone is insufficient. |
| Insufficient permission to create | Owner/admin check returns 403. Acceptance does not require existing board membership; a valid invite is the membership path. |
| Deleted/unavailable board | Board deletion cascades to invitations; later lookup returns 404. |
| Duplicate phone invitation | Existing membership or pending invite returns 409. Check and insert are not protected by a pending-invite uniqueness constraint/transactional lock, so concurrent duplicate creation is a race. |
| Concurrent acceptance | Invitation row and board membership creation use row locks, and membership uniqueness prevents duplicate rows. However accepted-state work occurs after the membership transaction; simultaneous requests can observe pending state before the first request updates it. Exact race outcome is not covered by tests. |
| Database/transaction failure | Phone invitation creation writes invitation and notification in one transaction. Phone rejection also updates status and creates notification inside its transaction. Acceptance's later activity/status/notification steps are outside the membership transaction and have the partial-completion behavior described above. Unhandled DB exceptions have no custom endpoint error mapping and may become server errors. |
| Rejection | `POST /api/boards/invitations/{invitation_id}/reject/` is implemented for the addressed phone invitee. Success is 200; wrong/non-pending invite is 404; expired invite is marked expired and returns 410. Rejection status, response time, and inviter notification are written in one transaction. |
| Cancellation/revocation | `BoardInvitation.Status.CANCELLED` exists in the model, but no invitation cancellation endpoint or handler was found. |
| Notification failure | Phone invite creation and rejection create notification rows within their transaction, so a DB failure there rolls back those grouped writes. Acceptance notifications are inserted after membership commit; a failure can leave membership, and possibly accepted status, without the notification. Notifications are in-app database records, not email/push. |
| Frontend handling | No frontend source, package manifest, invite route, API client, or UI error handling was found in the accessible project tree. All client actions shown in these diagrams are the backend contract, not verified frontend implementation. |

## Invitation API interactions

All paths are under `/api/boards/`. Every endpoint below requires an authenticated JWT unless stated otherwise; the current endpoints inherit DRF's default `LoggingJWTAuthentication` and `IsAuthenticated`.

| Method and endpoint | Request | Successful response | Important errors and behavior |
|---|---|---|---|
| `POST /{board_id}/invitations/` | `{phone_number}` for an existing account | 201 `{invitation_id, status}` | 400 invalid phone/self-invite; 403 non-owner/admin; 404 board/account missing; 409 already member or pending invite. |
| `POST /{board_id}/invite-link/` | No body | 201 `{url, expires_at}`; URL contains one-time raw bearer token | 403 non-owner/admin; 404 board missing. Invitation expires after seven days. |
| `GET /notifications/?type=board_invitation` | Optional type query; no body | 200 notification array scoped to recipient; each item may include `invitation_id`, board and actor metadata | 400 unknown notification type. There is no dedicated invitation retrieval endpoint. |
| `POST /invitations/{invitation_id}/accept/` | No body | 200 `{detail}` | 401 unauthenticated; 404 wrong user/not pending/not found; 410 expired. Already-member edge returns 200 without consuming invitation. |
| `POST /invitations/{invitation_id}/reject/` | No body | 200 `{detail}` | 401 unauthenticated; 404 wrong user/not pending/not found; 410 expired. |
| `POST /invite-links/{token}/accept/` | Token in URL; no body | 200 `{detail, board_id}` | 401 unauthenticated; 404 invalid/used/non-pending token; 410 expired. Token is not recipient-bound. |

The role endpoint and member removal/leave routes are separate membership-management APIs, not part of invitation acceptance. Relevant implementations are `boards/urls.py`, `boards/views/invitation_views.py`, `boards/serializers/invitation_serializers.py`, `boards/models.py` (`BoardInvitation`, `BoardMember`, `Notification`), and `boards/services/board_member_service.py`.
