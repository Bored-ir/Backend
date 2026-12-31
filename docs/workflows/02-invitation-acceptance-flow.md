# Invitation and acceptance workflows

## Invite an existing account by phone

`POST /api/boards/{board_id}/invitations/` requires an authenticated board owner or admin. The serializer applies the shared phone validator, which checks only the `09` prefix and 11-character length; the view then looks up an existing `User` by exact phone. Self-invites return 400, unknown accounts 404, existing membership or duplicate pending phone invitation 409. A successful request creates a seven-day `BoardInvitation` and an in-app `Notification` for the invitee in one transaction, then returns `invitation_id` and `status` with 201.

Duplicate detection is scoped to pending phone invitations on the same board and invited account; it does not block a new invitation after an earlier one is accepted, rejected, or expired. The membership and duplicate checks occur before the invitation-creation transaction, so simultaneous invite requests are not serialized by a lock in this handler. The invitation carries both `invited_user` and phone number; the phone number is not sufficient to accept it without matching the authenticated account.

The invitee discovers the invite through `GET /api/boards/notifications/` (optionally filtered by type `board_invitation`) and accepts or rejects with the invitation ID. There is no dedicated invitation retrieval endpoint in `boards/urls.py`.

```mermaid
sequenceDiagram
    actor Inviter
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant DB as PostgreSQL
    actor Invitee

    Inviter->>Frontend: Enter existing user's phone
    Frontend->>API: POST /api/boards/{board_id}/invitations/ {phone_number}
    API->>DB: verify owner/admin, look up user, check member/pending duplicate
    alt denied / unknown / duplicate
        API-->>Frontend: 403 / 404 / 409 (or 400 self-invite)
    else eligible
        API->>DB: transaction: insert invitation + recipient notification
        API-->>Frontend: 201 {invitation_id,status}
        Frontend-->>Inviter: Show result
        Invitee->>Frontend: Open invitation inbox
        Frontend->>API: GET /api/boards/notifications/?type=board_invitation
        API->>DB: select notifications where recipient=current user
        API-->>Frontend: notification list with invitation_id
        Frontend-->>Invitee: Present invitation action
        Invitee->>Frontend: Choose accept or reject
        Frontend->>API: POST /api/boards/invitations/{id}/accept/ or /reject/
        API->>DB: lock pending invitation addressed to current user
        alt not found, wrong recipient, already answered
            API-->>Frontend: 404
        else expired
            API->>DB: set status=expired
            API-->>Frontend: 410
        else accept
            API->>DB: create observer membership if absent
            API->>DB: update invitation and notify inviter
            API-->>Frontend: 200 Invitation accepted
        else reject
            API->>DB: set rejected/responded_at and notify inviter
            API-->>Frontend: 200 Invitation rejected
        end
    end
```

Membership creation is guarded by `get_or_create_board_member`, which locks the board, avoids duplicate membership, and assigns a color. New invitation members are observers. Acceptance locks the invitation row and matches both `invited_user=request.user` and `token_hash IS NULL`; an unrelated logged-in user cannot accept a phone invitation.

## Bearer invite link

`POST /api/boards/{board_id}/invite-link/` is owner/admin-only. It creates a random URL-safe token, stores only its SHA-256 digest, expires it after seven days, and returns a URL under `${FRONTEND_URL}/invite/{token}`. Creating a link does not create an inbox notification. An authenticated user submits `POST /api/boards/invite-links/{token}/accept/`. The view hashes the presented token, locks the pending row, expires it lazily if necessary, and creates observer membership. On first successful creation it associates the user with the invitation, marks it accepted, and notifies the inviter. The bearer token is not bound to a recipient identity, and the handler does not reject an invitee who already has a membership before attempting acceptance.

## Membership role changes, removal, and leaving

`PATCH /api/boards/{board_id}/members/{member_id}/role/` accepts `admin` or `observer`. The owner may assign either role. An admin can demote a non-admin member to observer, but cannot promote someone to admin or change an existing admin's role. The owner's role cannot be changed. Repeating the current role returns the member role response without writing activity or notification rows. A real change writes a board activity and sends a `member_role_changed` notification to the affected member.

Board owners and admins can remove another member; the owner cannot be removed. A member can leave through `DELETE /api/boards/{board_id}/members/leave/`, but the owner cannot leave. Both flows lock the membership row and, in the same transaction, record a board activity, remove that user's assignments from every card on the board, log card assignee-change activity, and delete the membership. Removing an assignee also cancels that user's pending card reminders through the assignee signal. These flows do not send a dedicated “removed/left” notification to the affected user.

Membership creation uses a separate helper that locks the board, checks for an existing `(board, user)` row, and chooses an avatar color not already used on that board when available. The database unique constraint remains the final duplicate guard. Invite accept handlers call this helper inside an invitation transaction, but perform invitation status and inviter notification writes after that transaction exits; see the consistency caveat below.

## Rejection, cancellation, and edge behavior

- Phone invitation rejection is implemented; it requires the addressed authenticated user. A valid rejection records `rejected` and `responded_at`, then notifies the inviter.
- Cancellation/revocation is not implemented as an API route in `boards/urls.py` or a handler in `invitation_views.py`.
- Expiration is checked during phone accept/reject and link acceptance. The record is then marked `expired` and the request receives 410. No periodic expiry task was found.
- Link tokens that do not match a pending invitation return 404 (“invalid or used”); expired links return 410.
- Acceptance records `responded_at`; the expiration path changes status to `expired` but does not set `responded_at`. Rejection records both `rejected` and `responded_at`.
- A user already in the board can encounter a subtle state issue on acceptance. Membership helper returns `created=False`; acceptance handlers only update invitation status and notify when `created=True`, then still return success. This may leave an invitation pending despite the response. A concurrent link acceptance can also race around the membership-created branch; the board lock and uniqueness constraint protect duplicate membership, but the separate invitation update does not make the whole lifecycle atomic.
- For both acceptance handlers, invitation status/notification writes occur after the transaction block that creates membership. A failure in that later phase can leave membership committed while invitation remains pending. This is a verified transaction boundary and an identified consistency gap.
- Deleting a board cascades to its invitations; no separate “board disappeared” acceptance response is coded beyond lookup failure behavior.

## Notifications and frontend boundary

Notifications are in-app database rows; `notify_user` suppresses self-notifications. Listing is scoped to the authenticated recipient, and marking read only updates a row owned by that recipient. No email/push delivery is involved in invitation code. The frontend (`Bored-ir/Frontend`) implements the invitation screens, invite-link route handling, and success/error presentation.
