# KarBoard Sequence Diagrams

## Introduction

The diagrams use these participants: the human user, the KarBoard web frontend (React 19 + Vite + TypeScript SPA, separate repository `Bored-ir/Frontend`), the Django REST API, account or invitation services, PostgreSQL, SimpleJWT, and SMS.IR where applicable. The frontend messages reflect verified client behavior: the access token is kept only in memory, the refresh cookie is sent with `credentials: include`, a 401 triggers one coordinated refresh with a single retry, and logout clears the in-memory token and private query caches.

The backend authenticates accounts by phone number and password. Phone OTP is used for registration and password recovery; there is no OTP-login endpoint in the inspected URL configuration. DRF uses `LoggingJWTAuthentication` and `IsAuthenticated` by default. A protected request sends an access JWT as `Authorization: Bearer <token>`. Login returns a 15-minute access token in JSON and sets a seven-day refresh JWT in an HttpOnly cookie. Refresh tokens are rotated and blacklist records are stored through SimpleJWT's Django database app.

## Notation and Legend

All diagrams use Mermaid `sequenceDiagram` syntax, which follows standard UML sequence diagram notation. Every diagram keeps the same participant order so the layers read left to right: human actor, frontend, backend, database, and external systems.

### Participants and layers

| Participant | Layer | Role in the diagrams |
|---|---|---|
| `User`, `Owner`, `Invitee` (`actor`) | Human actor | The person operating the KarBoard web app. |
| `Frontend` | Frontend | KarBoard web frontend (React 19 + Vite + TypeScript SPA, repository `Bored-ir/Frontend`). Keeps the access token in memory, sends the refresh cookie with `credentials: include`, retries once after a refresh, and clears private state on logout. |
| `API` | Backend | Django REST API (DRF views, serializers, and permission checks). |
| `OTPService`, `get_or_create_board_member`, `Signal Handler` | Backend service | Internal backend services: OTP verification, membership creation, and the `accounts.signals.create_user_profile` `post_save` handler. |
| `SimpleJWT` | Backend auth library | Issues, rotates, and blacklists access/refresh JWTs. |
| `CAPTCHA store`, `DB` | Database | PostgreSQL tables for CAPTCHA challenges, OTPs, users, invitations, notifications, and SimpleJWT outstanding/blacklist records. |
| `SMS` | External system | SMS.IR, called synchronously when an OTP must be delivered. |
| `Beat`, `Broker`, `Worker`, `send_due_card_reminders`, `notify_user` | Async / background | Celery Beat scheduler, Redis broker, Celery worker, the reminder task, and the notification helper (used in the notifications workflow). |

### Notation

| Symbol | Mermaid syntax | Meaning |
|---|---|---|
| Stick figure | `actor User` | Human actor outside the system. |
| Box with lifeline | `participant API as Django API` | System component or participant. |
| Solid line, filled arrowhead | `A->>B: message` | Synchronous request or call; the caller waits for the reply. |
| Dashed line, filled arrowhead | `B-->>A: message` | Response or return message. |
| Solid line, chevron arrowhead | `A-)B: message` | Asynchronous message (fire-and-forget); the sender does not wait. |
| `alt` / `else` / `end` | `alt ... else ... end` | Alternative fragment: conditional branches and error flows. |
| `opt` / `end` | `opt ... end` | Optional fragment: executed only when the condition holds. |
| `Note over` | `Note over A,B: text` | Annotation or comment attached to participants. |
| Self-arrow | `A->>A: message` | Internal processing by the same participant. |

Asynchronous notation (`-)`) is used in the notifications/reminders workflow (Celery Beat publishes to the Redis broker, which delivers the task message to the Celery worker) in [docs/workflows/05-notifications-and-reminders.md](workflows/05-notifications-and-reminders.md) and rendered as [sequence-reminders.png](diagrams/sequence-reminders.png).

Arrowhead note: Mermaid draws `-->>` as a dashed line with the same filled arrowhead as `->>`, and draws `-)` as a solid line with a filled chevron rather than a true open arrowhead. The table above and the visual legend below describe what Mermaid actually renders.

### Visual legend

```mermaid
sequenceDiagram
    participant A as Caller
    participant B as Callee
    Note over A,B: Sequence diagram notation legend
    A->>B: Synchronous request or call (solid line, filled arrowhead)
    B-->>A: Response or return (dashed line, filled arrowhead)
    A-)B: Asynchronous message (solid line, chevron arrowhead)
    alt Alternative fragment
        B-->>A: Branch 1 (condition true)
    else
        B-->>A: Branch 2 (condition false)
    end
    opt Optional fragment
        B-->>A: Executed only when condition holds
    end
    Note over A,B: Note / annotation
```

![Sequence diagram notation legend](diagrams/sequence-legend.png)

## Diagram Index

| # | Diagram | PNG | Section |
|---|---|---|---|
| 1 | OTP request flow | [sequence-otp-request.png](diagrams/sequence-otp-request.png) | [OTP request flow](#otp-request-flow) |
| 2 | OTP verification and JWT issuance | [sequence-otp-verification.png](diagrams/sequence-otp-verification.png) | [OTP verification and JWT issuance](#otp-verification-and-jwt-issuance) |
| 3 | Password recovery | [sequence-password-recovery.png](diagrams/sequence-password-recovery.png) | [Password recovery](#password-recovery) |
| 4 | Refresh token flow | [sequence-refresh-token.png](diagrams/sequence-refresh-token.png) | [Refresh token flow](#refresh-token-flow) |
| 5 | Logout flow | [sequence-logout.png](diagrams/sequence-logout.png) | [Logout flow](#logout-flow) |
| 6 | Invitation creation | [sequence-invitation-creation.png](diagrams/sequence-invitation-creation.png) | [Invitation creation](#invitation-creation) |
| 7 | Invitation retrieval | [sequence-invitation-retrieval.png](diagrams/sequence-invitation-retrieval.png) | [Invitation retrieval](#invitation-retrieval) |
| 8 | Invitation acceptance | [sequence-invitation-acceptance.png](diagrams/sequence-invitation-acceptance.png) | [Invitation acceptance](#invitation-acceptance) |
| 9 | Invitation rejection | [sequence-invitation-rejection.png](diagrams/sequence-invitation-rejection.png) | [Invitation rejection](#invitation-rejection) |
| 10 | Notifications and reminders (async) | [sequence-reminders.png](diagrams/sequence-reminders.png) | [Scheduled delivery](workflows/05-notifications-and-reminders.md#scheduled-delivery) |

The rendered PNGs live in [docs/diagrams/](diagrams/). The visual notation legend is [sequence-legend.png](diagrams/sequence-legend.png).

## Authentication Flow

The authentication sequences cover registration OTP delivery and verification, phone/password login, refresh rotation, logout, and password recovery. They show backend contracts and database/provider interactions; the separate frontend (`Bored-ir/Frontend`) keeps the access token in memory, sends the refresh cookie with `credentials: include`, and retries once after a successful refresh.

### OTP request flow

Registration first obtains a CAPTCHA challenge from `GET /api/accounts/captcha/` (the third-party `/captcha/` package route also exists). The custom endpoint returns a `captcha_key` and absolute `captcha_image` URL; the user solves that image in the client. `POST /api/accounts/send-otp/` accepts `phone`, `captcha_key`, and `captcha_value`. Its serializer checks the phone using the shared validator, which enforces only the `09` prefix and length 11; it does not verify that every character is numeric or normalize alternate formats.

The API verifies and consumes the CAPTCHA challenge under a database transaction. A challenge is deleted on both a correct and incorrect/expired attempt, so it is single-use. If valid, `OTPService` marks previous unused registration OTPs for that destination used, generates a six-digit code with `secrets`, and stores the code, purpose, expiry, and attempt state in PostgreSQL. The expiry setting is five minutes. The API then calls SMS.IR synchronously. A successful send returns 200. A provider error, including missing `SMS_IR_API_KEY`, returns 502; the OTP row has already been created and remains until expiry or a later send supersedes it. A database exception is not mapped by this view to a specific API error and is expected to surface as a server error.

Password-recovery OTP uses `POST /api/accounts/password/forgot/`. Like registration, it requires a CAPTCHA: the serializer accepts either a local `captcha_key` + `captcha_value` pair or an external `captcha_token`, and returns 400 when neither is supplied. `CaptchaService` verifies the challenge (falling back to a supplied local challenge if the external provider is unreachable); an incorrect or expired challenge returns 400, and an unreachable external provider with no local fallback returns 503. The serializer then returns 400 when that phone has no account, so the endpoint reveals account existence. It stores the OTP before the synchronous SMS call, with the same 502 delivery behavior.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant CAPTCHA as CAPTCHA store (PostgreSQL)
    participant OTP as OTPService
    participant DB as PostgreSQL
    participant SMS as SMS.IR

    User->>Frontend: Enter phone and solve CAPTCHA
    Frontend->>API: GET /api/accounts/captcha/
    API->>CAPTCHA: Generate challenge
    API-->>Frontend: 200 {captcha_key, captcha_image}
    Frontend->>API: POST /api/accounts/send-otp/ {phone,captcha_key,captcha_value}
    API->>API: Validate phone format
    alt Phone invalid
        API-->>Frontend: 400 validation error
    else Phone valid
        API->>CAPTCHA: Lock, compare answer and consume challenge
        alt CAPTCHA missing, expired or incorrect
            API-->>Frontend: 400 CAPTCHA error
        else CAPTCHA valid
            API->>OTP: Generate registration code
            OTP->>DB: Mark previous unused same-purpose OTPs used and insert OTP row
            API->>SMS: Send verification code synchronously
            alt SMS provider fails
                SMS-->>API: Provider error
                API-->>Frontend: 502 with stored OTP remaining until expiry or supersession
            else SMS sent
                SMS-->>API: Delivery accepted
                API-->>Frontend: 200 {message: OTP sent successfully}
            end
        end
    end
```

No DRF throttle classes are configured, so no application-level OTP rate limit or 429 response is implemented in the inspected settings. Deployment-level limits are outside this repository. CAPTCHA is configured with length 5 and timeout 5 in `config/settings.py`; the exact client display and retry behavior are not available.

### OTP verification and JWT issuance

There is no separate registration-OTP verification endpoint. `POST /api/accounts/register/` accepts `phone`, `otp`, `password`, and `confirm_password`; serializer validation checks the phone is not already registered and asks `OTPService` to verify the latest registration OTP under a row lock. A correct registration OTP is immediately marked used. That occurs before the serializer compares the two password fields and before the user is inserted, so a mismatch or later user-creation failure can consume an otherwise valid OTP. Wrong codes increment `attempt_count`; the configured maximum is five. Used, expired, absent, or exhausted OTPs fail validation. Registration creates the user with the phone marked verified and `display_name` initialized to the phone; the `post_save` handler `accounts.signals.create_user_profile` (which runs only when `created` is true) creates the one-to-one `Profile`. The signal runs synchronously inside `save()` before it returns, so the Profile row is inserted before the surrounding transaction commits (commit timing follows any outer transaction). The response is 201 with `id`, `phone_number`, `display_name`, and a message. Registration does not issue JWTs.

After registration, the client must call `POST /api/accounts/login/` with `phone` and `password`. The view validates credentials and active status, creates a SimpleJWT refresh token, returns its 15-minute access token in JSON, and sets the refresh token in the `refresh` cookie. Invalid credentials and inactive accounts return 400 serializer errors. The login endpoint itself is public.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant OTP as OTPService
    participant Signal as Signal Handler (accounts.signals)
    participant DB as PostgreSQL
    participant JWT as SimpleJWT

    User->>Frontend: Submit phone, OTP and password fields
    Frontend->>API: POST /api/accounts/register/ {phone,otp,password,confirm_password}
    API->>DB: Check phone is not already registered
    API->>OTP: Verify latest registration OTP
    OTP->>DB: SELECT latest OTP FOR UPDATE
    alt Missing, used, expired, exhausted or incorrect OTP
        OTP->>DB: Increment attempt count for incorrect code
        API-->>Frontend: 400 validation error and no user is created
    else Correct OTP
        OTP->>DB: Mark OTP used
        API->>API: Compare password and confirmation
        alt Password mismatch or user creation fails
            API-->>Frontend: 400 or server error with OTP already consumed
        else Passwords match
            API->>DB: INSERT User (phone verified)
            DB-->>API: User row inserted
            API->>Signal: post_save(User, created=True) (synchronous, inside save())
            Signal->>DB: INSERT Profile
            DB-->>Signal: Profile row inserted
            Signal-->>API: Signal execution completed
            API->>DB: COMMIT (when no outer transaction defers it)
            API-->>Frontend: 201 {id,phone_number,display_name,message}
            Frontend->>API: POST /api/accounts/login/ {phone,password}
            API->>DB: Authenticate user and check is_active
            alt Unknown user, wrong password or inactive account
                API-->>Frontend: 400 credential/account error
            else Active account authenticated
                API->>JWT: Create refresh JWT and derive access JWT
                JWT-->>API: Refresh JWT + 15-minute access JWT
                API-->>Frontend: 200 {message,access} + Set-Cookie refresh
            end
        end
    end
```

### Password recovery

Password recovery is a distinct OTP purpose: `POST /api/accounts/password/verify-otp/` accepts `phone` and `otp`, verifies the latest `forgot_password` OTP, and marks it verified rather than used. A second verification attempt is rejected. `POST /api/accounts/password/reset/` accepts `phone`, `password`, and `password_confirm`; it locks the verified, unused OTP and user, allows reset only within five minutes of `verified_at`, changes the password, and consumes the OTP. Reset does not revoke existing access tokens or explicitly blacklist existing refresh tokens. The configured OTP max attempts applies to verification. The separate authenticated `POST /api/accounts/change-password/request-otp/` reads `request.user.phone`, while the custom model field is `phone_number`; the custom `User` model only defines `phone_number`, so normal users receive a 400 before SMS is sent. There is no separate authenticated password-change completion route in `accounts/urls.py`.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant CAPTCHA as CAPTCHA store (PostgreSQL)
    participant OTP as OTPService
    participant DB as PostgreSQL
    participant SMS as SMS.IR

    User->>Frontend: Request password reset with phone
    Frontend->>API: GET /api/accounts/captcha/
    API->>CAPTCHA: Generate challenge
    API-->>Frontend: 200 {captcha_key, captcha_image}
    User->>Frontend: Solve CAPTCHA
    Frontend->>API: POST /api/accounts/password/forgot/ {phone,captcha_key,captcha_value}
    API->>API: Serializer validates phone and requires CAPTCHA (key+value or token)
    alt Phone invalid or CAPTCHA missing
        API-->>Frontend: 400 validation error
    else Input valid
        API->>CAPTCHA: Verify and consume challenge (local store or Turnstile token)
        alt CAPTCHA provider unavailable
            API-->>Frontend: 503 CAPTCHA service unavailable
        else CAPTCHA invalid or expired
            API-->>Frontend: 400 CAPTCHA error
        else CAPTCHA valid
            API->>DB: Check that the account exists
            alt Unknown phone
                API-->>Frontend: 400 validation error
            else Account found
                API->>OTP: Generate forgot_password OTP
                OTP->>DB: Store code, expiry and attempt state
                API->>SMS: Send code synchronously
                alt SMS delivery fails
                    SMS-->>API: Provider error
                    API-->>Frontend: 502 with OTP row remaining stored
                else SMS accepted
                    SMS-->>API: Delivery accepted
                    API-->>Frontend: 200 {message}
                    Frontend->>API: POST /api/accounts/password/verify-otp/ {phone,otp}
                    API->>OTP: Verify code and mark it verified
                    OTP->>DB: Lock latest matching OTP and update verified_at
                    alt Invalid, expired, reused or exhausted code
                        API-->>Frontend: 400 validation error
                    else Code verified
                        API-->>Frontend: 200 {message}
                        Frontend->>API: POST /api/accounts/password/reset/ {phone,password,password_confirm}
                        API->>DB: Lock recent verified OTP and User, set password, and consume OTP
                        alt OTP absent/too old or passwords invalid
                            API-->>Frontend: 400 validation error
                        else Password updated
                            API-->>Frontend: 200 {message}
                        end
                    end
                end
            end
        end
    end
```

### Refresh token flow

The refresh endpoint requires no request body and reads the `refresh` cookie. The client must transmit that cookie for refresh to work; the frontend sends the cookie with `credentials: include`. `TokenRefreshSerializer` validates the token, including SimpleJWT blacklist behavior. On success the API returns a new access token. With rotation enabled, SimpleJWT returns a replacement refresh token; the API replaces the cookie with the same HttpOnly, Secure-when-not-DEBUG, SameSite=Lax, path, and max-age attributes. The prior refresh token is blacklisted after rotation.

If the cookie is missing, the API returns 401 and does not issue a replacement. An invalid, expired, or blacklisted token returns 401 and the view deletes the refresh cookie. A protected request without a usable access JWT is rejected by the configured JWT authentication/default permission path (normally 401). Access-token expiry does not automatically trigger a browser retry in backend code. The view has no custom serialization or lock for simultaneous refresh requests: a request using a refresh token after another request rotates/blacklists it should fail; the outcome of truly concurrent refresh requests is not covered by repository tests and is not guaranteed by this endpoint's code.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant JWT as SimpleJWT
    participant DB as PostgreSQL blacklist tables

    User->>Frontend: Continue after access token expires
    Frontend->>API: POST /api/accounts/refresh/ with refresh cookie and no body
    API->>API: Read configured refresh cookie
    alt Cookie missing
        API-->>Frontend: 401 {detail: Refresh token is missing}
    else Cookie present
        API->>JWT: Validate refresh token and blacklist state
        JWT->>DB: Check outstanding/blacklisted token records
        alt Invalid, expired or blacklisted
            API-->>Frontend: 401 and delete refresh cookie
        else Valid and rotation succeeds
            JWT->>DB: Blacklist old token and persist rotated token
            JWT-->>API: New access JWT and replacement refresh JWT
            API-->>Frontend: 200 {access} + replacement Set-Cookie
        end
    end
    opt Concurrent refresh uses the same old cookie
        Frontend->>API: Another POST /refresh/ with old cookie
        Note over API,DB: No endpoint-level lock or concurrent-refresh contract is implemented
    end
```

### Logout flow

`POST /api/accounts/logout/` is public and has no body. It does not require a valid access JWT. When the refresh cookie contains a token that can be parsed, the view attempts to blacklist it. `TokenError` for an invalid, expired, or already-blacklisted token is ignored. The endpoint then returns 200 and deletes the cookie using its configured path and SameSite attributes. With no cookie or a token error, the response still succeeds. Other database/runtime errors during blacklist processing are not explicitly caught and may prevent the success response and cookie deletion from being produced.

The endpoint only revokes the refresh token presented in the cookie; already-issued access JWTs are not explicitly revoked and remain usable until their normal expiry. Frontend deletion of in-memory/local state is client behavior and cannot be verified here.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant JWT as SimpleJWT
    participant DB as PostgreSQL blacklist tables

    User->>Frontend: Choose logout
    Frontend->>API: POST /api/accounts/logout/ (send refresh cookie if present)
    API->>API: Read refresh cookie
    alt Cookie absent
        API-->>Frontend: 200 {message: Logout successful} and clear cookie
    else Cookie present and parseable
        API->>JWT: Blacklist refresh token
        JWT->>DB: Persist blacklist record
        alt Token invalid, expired or already blacklisted
            JWT-->>API: TokenError is ignored
        else Blacklist succeeds
            JWT-->>API: Revoked
        end
        API-->>Frontend: 200 {message: Logout successful} and clear cookie
    end
    Frontend->>Frontend: Clear in-memory access token and private query caches
```

## Authentication Alternative and Error Flows

| Scenario | Observed behavior |
|---|---|
| Invalid phone at registration OTP request | The shared validator checks only `09` prefix and 11-character length; failure is a serializer 400. It does not check numeric characters. |
| Invalid/expired/missing CAPTCHA | Challenge is consumed/deleted if present; OTP is not created; send and forgot-password endpoints return 400. |
| CAPTCHA provider unavailable | Forgot-password with only an external token returns 503; when a local challenge is also supplied, `CaptchaService` falls back to local verification. |
| SMS provider failure | 502 response; OTP was already stored and remains until expiry or superseding send. |
| Invalid OTP | 400 during registration/reset verification; wrong attempt increments the row count. The fifth wrong attempt reaches the configured maximum. |
| Expired or reused OTP | Verification fails; registration uses the code once. Password-reset verification marks verified, rejects a repeated verify, then reset consumes it. |
| Rate limit exceeded | No DRF throttle is configured. OTP max attempts limits code guesses, not request rate; no application 429 is implemented. Infrastructure-level rate limits are unverified. |
| Unknown phone during registration | Registration can request a code for any syntactically accepted phone, but account is created only after a valid OTP. |
| Unknown phone during forgot-password request | 400 from serializer, revealing that no account exists for that phone. |
| Unknown/inactive user or bad login credentials | 400 serializer error, not a distinct 401 response. |
| Missing/invalid/expired access JWT on protected route | JWT authentication plus `IsAuthenticated` rejects the request, normally with 401. No frontend refresh/retry behavior is verified. |
| Missing refresh cookie | Refresh returns 401; cookie is not explicitly cleared in this branch. |
| Invalid/expired/revoked refresh token | Refresh returns 401 and deletes the cookie. Logout ignores `TokenError`, returns 200, and clears cookie. |
| Concurrent refresh | No endpoint-level lock exists. Reuse of a token after successful rotation should be rejected by blacklist validation, but simultaneous-request outcome is untested/unverified. |
| Database failure | Views do not define a consistent custom database-error response; an unhandled failure may produce a server error. Exact response depends on runtime/error middleware. |

## Invitation Acceptance Flow

### Invitation overview

An invitation connects a `Board` to its inviter and, for phone invitations, an existing `User`; an invite-link invitation instead stores a SHA-256 hash of a bearer token until it is accepted. `BoardMember` is a separate `(board, user)` relationship with a database uniqueness constraint. The board owner is stored on `Board.owner`, not necessarily as a membership row. Newly created invitees join as `observer` (display label “Member”).

The backend authenticates all invitation and notification endpoints with JWT. Only the board owner or a member with the board-scoped `admin` role can invite. The backend owns permission and lifecycle checks. The separate KarBoard web frontend implements route handling, notification UI, invite-link delivery, and result/error presentation.

### Invitation creation

#### Invite an existing account by phone

`POST /api/boards/{board_id}/invitations/` requires an authenticated owner/admin. The view first looks up the board and checks permission (404 missing board, 403 insufficient role). `PhoneInvitationCreateSerializer` requires `phone_number` matching `^09\d{9}$` and maximum length 11; unlike the registration validator, this does require nine digits after `09`. It then looks up an existing account by exact phone. Unknown account returns 404, self-invitation 400, existing membership 409, and an already-pending phone invitation for the same board/user 409.

On success, one database transaction inserts a seven-day pending `BoardInvitation` and an in-app `Notification` for the invitee. The response is 201 `{invitation_id, status}`. Notification delivery here is a PostgreSQL row; this path does not call email, SMS, push, or an external notification provider. The membership and pending-duplicate checks happen before the creation transaction and there is no database uniqueness constraint for pending invitations, so simultaneous duplicate requests can race.

#### Create a bearer invite link

`POST /api/boards/{board_id}/invite-link/` uses the same authenticated owner/admin check and has no request body. The server generates a random URL-safe token, stores only its SHA-256 digest in a pending `BoardInvitation`, sets expiry to seven days, and returns 201 `{url, expires_at}`. The URL is constructed as `${FRONTEND_URL}/invite/{token}`. Creating a link does not create a notification or assign the invitation to a specific user. Possession of the token plus an authenticated account is sufficient for acceptance. The client/UI distribution of the returned URL is not verified.

```mermaid
sequenceDiagram
    actor Owner as Board owner or admin
    participant Frontend as KarBoard web frontend (React SPA)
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
            Frontend-->>Owner: Show result
        end
    end
```

### Invitation retrieval

There is no `GET invitation detail` endpoint. A phone invitee retrieves the invitation identifier through `GET /api/boards/notifications/?type=board_invitation`. The endpoint filters notifications by `recipient=request.user`, optionally filters notification type, and returns serialized fields including `invitation_id`, board information, actor, and timestamps. A notification owned by another user cannot be read through this list.

For an invite link, the owner receives the URL from the creation response. The token is not retrieved from a later detail endpoint; only its hash is persisted. How the owner sends the URL and how the frontend route displays it are outside verified backend behavior. To accept, the authenticated client posts the token to the API endpoint described below.

```mermaid
sequenceDiagram
    actor Invitee as Invited user
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant DB as PostgreSQL

    Invitee->>Frontend: Open invitation inbox
    Frontend->>API: GET /api/boards/notifications/?type=board_invitation
    API->>DB: Select notifications where recipient=current authenticated user
    DB-->>API: Notification rows including invitation_id
    API-->>Frontend: 200 serialized notification list
    Frontend-->>Invitee: Present invitation action
```

### Invitation acceptance

#### Phone invitation

The client submits `POST /api/boards/invitations/{invitation_id}/accept/` with no body and a Bearer access JWT. Inside a transaction, the API locks a row matching the identifier, `invited_user=request.user`, `token_hash IS NULL`, and `status=pending`. A missing row, wrong recipient, already answered invitation, cancelled invitation, or non-phone token invitation all return 404. An expired invitation is marked `expired` and returns 410; this expiry check is lazy and does not set `responded_at`.

For a valid pending invite, `get_or_create_board_member` locks the board, creates an observer membership when absent, and chooses an available avatar color when possible. The `(board,user)` database unique constraint is the final duplicate guard. After the membership transaction commits, if membership was newly created, the view logs a board activity, marks the invitation accepted with `responded_at`, and creates an acceptance notification for the inviter. It then returns 200 `{detail: "Invitation accepted."}`. The response does not include `board_id` for phone acceptance.

If the user was already a member, the helper returns `created=False`; the handler skips status update and notification but still returns 200. Thus the invitation can remain pending even though the response says it was accepted. The backend does not explicitly reject this case or repair the invitation status.

#### Invite-link acceptance

The authenticated client posts `POST /api/boards/invite-links/{token}/accept/` with no body. The API hashes the supplied token and locks a pending invitation with that digest. Invalid, already accepted, or otherwise non-pending tokens return 404. Expired links are marked `expired` and return 410. A valid link creates an observer membership through the same board-locking helper. It is not bound to a recipient: any authenticated holder can accept it. If membership is newly created, the API associates the current user with the invitation, sets `accepted` and `responded_at`, logs activity, and notifies the inviter; success is 200 `{detail, board_id}`. As with phone acceptance, an existing membership makes `created=False`, causing the handler to return success without consuming the invitation.

The membership creation runs in an atomic block with the locked invitation, but the accepted status, activity, and notification are handled after that block. Therefore membership can commit even if later work fails. More precisely: if activity logging or invitation update fails, membership may be committed while the invite remains pending; if notification creation fails after invitation save, membership and accepted status may be committed without the inviter notification. This is a real partial-completion window, not a single atomic lifecycle transaction.

```mermaid
sequenceDiagram
    actor Invitee as Authenticated invitee
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant Member as get_or_create_board_member
    participant DB as PostgreSQL

    Invitee->>Frontend: Choose accept from inbox or open invite-link route
    alt Phone invitation
        Frontend->>API: POST /api/boards/invitations/{invitation_id}/accept/
        API->>DB: SELECT pending phone invitation FOR UPDATE (recipient, type, status)
    else Bearer invite link
        Frontend->>API: POST /api/boards/invite-links/{token}/accept/
        API->>API: SHA-256 hash token
        API->>DB: SELECT pending invitation FOR UPDATE by token hash
    end
    alt No matching pending invitation
        API-->>Frontend: 404 not found, wrong recipient, used or invalid token
    else Invitation expired
        API->>DB: Set status=expired
        API-->>Frontend: 410 expired
    else Valid pending invitation
        API->>Member: get_or_create_board_member(board, user)
        Member->>DB: Lock board, get or create unique observer membership
        DB-->>Member: Membership and created flag
        Member-->>API: Membership and created flag
        alt Membership newly created
            API->>DB: Log board activity
            API->>DB: Set invitation accepted/responded_at (and invited_user for link)
            API->>DB: Insert inviter notification
            API-->>Frontend: 200 success, with board_id also returned for link acceptance
        else Membership already exists
            Note over API,DB: Invitation status is not updated in this branch
            API-->>Frontend: 200 success while invitation may remain pending
        end
    end
```

### Invitation rejection

The invited account can reject a phone invitation through the authenticated rejection endpoint. The view locks a pending invitation scoped to the current user, lazily marks it expired when necessary, and otherwise writes the rejected status and inviter notification in one database transaction.

```mermaid
sequenceDiagram
    actor Invitee as Invited user
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant DB as PostgreSQL

    Invitee->>Frontend: Choose reject
    Frontend->>API: POST /api/boards/invitations/{invitation_id}/reject/ (Bearer access JWT)
    API->>DB: Lock pending phone invitation for current user
    alt Missing, wrong recipient or non-pending invitation
        API-->>Frontend: 404 invitation not found or no longer pending
    else Invitation expired
        API->>DB: Set status=expired
        API-->>Frontend: 410 invitation expired
    else Pending invitation
        API->>DB: Set status=rejected and responded_at, then create inviter notification in the same transaction
        DB-->>API: Commit
        API-->>Frontend: 200 {detail: Invitation rejected.}
    end
```

## Invitation Alternative and Error Flows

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
| Frontend handling | Implemented in the separate KarBoard web frontend (`Bored-ir/Frontend`). |

## Frontend, Backend, and Database Interactions

The frontend participants in the diagrams represent the separate KarBoard web frontend (React 19 + Vite + TypeScript SPA, repository `Bored-ir/Frontend`). Backend endpoint paths, views, serializers, services, and persistence behavior below are verified against the Django source. The API tables above identify request methods, inputs, response status/payloads, and the main errors.

### Authentication endpoint reference

All paths below are under `/api/accounts/`. Public endpoints use `AllowAny`; protected calls use the default JWT authentication and `IsAuthenticated` unless noted.

| Method and endpoint | Auth | Request | Successful response | Important errors |
|---|---|---|---|---|
| `GET /captcha/` | Public | None | 200 `{captcha_key, captcha_image}` | Schema lists 503 if CAPTCHA service unavailable; other failures are runtime-dependent. A package CAPTCHA route also exists at `/captcha/`. |
| `POST /send-otp/` | Public | `{phone, captcha_key, captcha_value}` | 200 `{message}` | 400 validation/CAPTCHA; 502 SMS failure. |
| `POST /register/` | Public | `{phone, otp, password, confirm_password}` | 201 `{id, phone_number, display_name, message}` | 400 phone/OTP/password errors; unhandled persistence failure may be 500. |
| `POST /login/` | Public | `{phone, password}` | 200 `{message, access}` and refresh `Set-Cookie` | 400 invalid credentials or disabled account. |
| `POST /refresh/` | Public; authentication classes disabled | No body; refresh cookie required | 200 `{access}` and rotated cookie when returned by SimpleJWT | 401 missing/invalid/expired/revoked cookie; invalid token branch deletes cookie. |
| `POST /logout/` | Public; authentication classes disabled | No body; refresh cookie optional | 200 `{message}` and cookie deletion | Token parsing/blacklist `TokenError` is swallowed; other runtime/database failures are not explicitly handled. |
| `POST /password/forgot/` | Public | `{phone, captcha_key, captcha_value}` or `{phone, captcha_token}` | 200 `{message}` | 400 missing/invalid CAPTCHA or unknown phone; 503 CAPTCHA provider unavailable; 502 SMS failure. |
| `POST /password/verify-otp/` | Public | `{phone, otp}` | 200 `{message}` | 400 invalid, expired, reused, or over-attempt OTP. |
| `POST /password/reset/` | Public | `{phone, password, password_confirm}` | 200 `{message}` | 400 unknown phone, mismatch, or missing/expired verified OTP. |
| `POST /change-password/request-otp/` | Protected | No body | Intended 200 `{message, phone}` | 401 unauthenticated; 400 because the custom user model has `phone_number`, not `phone`; the view returns before sending SMS. 502 if SMS delivery is reached and fails. |

`POST /api/token/verify/` is a separate public SimpleJWT verification route; it accepts a token payload and returns 200 when valid, with invalid-token behavior handled by the serializer/DRF. Access and refresh tokens use HS256 signed by Django's `SECRET_KEY`. Redis is not used for OTP or token blacklist state in this configuration; OTP and SimpleJWT outstanding/blacklist records are database-backed.

### Invitation endpoint reference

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

For authentication, account views and serializers call `OTPService` and `CaptchaService`; OTP and CAPTCHA state lives in PostgreSQL, JWT outstanding/blacklist records use the SimpleJWT database app, and OTP messages go to SMS.IR synchronously. Login returns the access token in JSON and sets the refresh cookie. The client must send that cookie to refresh/logout and attach access JWTs as Bearer credentials for protected calls, and the frontend does so (Bearer access token from memory, refresh cookie with `credentials: include`).

For invitations, `boards/views/invitation_views.py` handles create, list, accept, reject, and invite-link routes. It uses serializers for phone input and notifications, `get_or_create_board_member` for membership creation, and board activity/notification services for side effects. PostgreSQL stores invitations, memberships, and in-app notifications. No email, SMS, push service, or Redis participates in the invitation workflow.

## Sequence Diagram Summary

The authentication diagrams cover OTP challenge and delivery, registration verification, password login, JWT cookie issuance and rotation, logout, and supported error responses. The invitation diagrams cover owner/admin creation, recipient-scoped notification retrieval, phone and bearer-link acceptance, rejection, expiry, authorization, duplicate membership, and database-backed side effects. Both workflows make frontend/backend/database boundaries explicit and mark client behavior that the repository cannot verify.
