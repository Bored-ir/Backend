# Authentication workflow

## Overview

The backend authenticates accounts by phone number and password. Phone OTP is used for registration and password recovery; there is no OTP-login endpoint in the inspected URL configuration. DRF uses `LoggingJWTAuthentication` and `IsAuthenticated` by default. A protected request sends an access JWT as `Authorization: Bearer <token>`. Login returns a 15-minute access token in JSON and sets a seven-day refresh JWT in an HttpOnly cookie. Refresh tokens are rotated and blacklist records are stored through SimpleJWT's Django database app.

The frontend is the separate KarBoard web app (React 19 + Vite + TypeScript SPA, repository `Bored-ir/Frontend`). Client behavior is verified from that source: the access token is kept only in memory, the refresh cookie is sent with `credentials: include`, a 401 triggers one coordinated refresh with a single retry, and logout clears the in-memory token and private query caches.

## OTP request flow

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
    participant Signal as Signal Handler (accounts.signals)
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
            OTP->>DB: Mark previous unused same-purpose OTPs used, insert OTP row
            OTP->>SMS: Send verification code synchronously
            alt SMS provider fails
                SMS-->>OTP: Provider error
                OTP-->>API: Error
                API-->>Frontend: 502, stored OTP remains until expiry/supersession
            else SMS sent
                SMS-->>OTP: Delivery accepted
                API-->>Frontend: 200 {message: OTP sent successfully}
            end
        end
    end
```

No DRF throttle classes are configured, so no application-level OTP rate limit or 429 response is implemented in the inspected settings. Deployment-level limits are outside this repository. CAPTCHA is configured with length 5 and timeout 5 in `config/settings.py`; the exact client display and retry behavior are not available.

## OTP verification and JWT issuance

There is no separate registration-OTP verification endpoint. `POST /api/accounts/register/` accepts `phone`, `otp`, `password`, and `confirm_password`; serializer validation checks the phone is not already registered and asks `OTPService` to verify the latest registration OTP under a row lock. A correct registration OTP is immediately marked used. That occurs before the serializer compares the two password fields and before the user is inserted, so a mismatch or later user-creation failure can consume an otherwise valid OTP. Wrong codes increment `attempt_count`; the configured maximum is five. Used, expired, absent, or exhausted OTPs fail validation. Registration creates the user with the phone marked verified and `display_name` initialized to the phone; a `post_save` signal creates the one-to-one `Profile`. The signal runs inside `save()` before it returns, so the Profile row is inserted before the surrounding transaction commits (commit timing follows any outer transaction). The response is 201 with `id`, `phone_number`, `display_name`, and a message. Registration does not issue JWTs.

After registration, the client must call `POST /api/accounts/login/` with `phone` and `password`. The view validates credentials and active status, creates a SimpleJWT refresh token, returns its 15-minute access token in JSON, and sets the refresh token in the `refresh` cookie. Invalid credentials and inactive accounts return 400 serializer errors. The login endpoint itself is public.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant OTP as OTPService
    participant DB as PostgreSQL
    participant JWT as SimpleJWT

    User->>Frontend: Submit phone, OTP and password fields
    Frontend->>API: POST /api/accounts/register/ {phone,otp,password,confirm_password}
    API->>DB: Check phone is not already registered
    API->>OTP: Verify latest registration OTP
    OTP->>DB: SELECT latest OTP FOR UPDATE
    alt Missing, used, expired, exhausted or incorrect OTP
        OTP->>DB: Increment attempt count for incorrect code
        API-->>Frontend: 400 validation error, no user created
    else Correct OTP
        OTP->>DB: Mark OTP used
        API->>API: Compare password and confirmation
        alt Password mismatch or user creation fails
            API-->>Frontend: 400 or server error, OTP remains consumed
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

Password recovery is a distinct OTP purpose: `POST /api/accounts/password/verify-otp/` accepts `phone` and `otp`, verifies the latest `forgot_password` OTP, and marks it verified rather than used. A second verification attempt is rejected. `POST /api/accounts/password/reset/` accepts `phone`, `password`, and `password_confirm`; it locks the verified, unused OTP and user, allows reset only within five minutes of `verified_at`, changes the password, and consumes the OTP. Reset does not revoke existing access tokens or explicitly blacklist existing refresh tokens. The configured OTP max attempts applies to verification. The separate authenticated `POST /api/accounts/change-password/request-otp/` reads `request.user.phone`, while the custom model field is `phone_number`; it therefore appears to fail for normal users before sending. There is no separate authenticated password-change completion route in `accounts/urls.py`.

## Refresh token flow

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
    Frontend->>API: POST /api/accounts/refresh/ (send refresh cookie, no body)
    API->>API: Read configured refresh cookie
    alt Cookie missing
        API-->>Frontend: 401 {detail: Refresh token is missing}
    else Cookie present
        API->>JWT: Validate refresh token and blacklist state
        JWT->>DB: Check outstanding/blacklisted token records
        alt Invalid, expired or blacklisted
            API-->>Frontend: 401, delete refresh cookie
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

## Logout flow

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
        API-->>Frontend: 200 {message: Logout successful}, clear cookie
    else Cookie present and parseable
        API->>JWT: Blacklist refresh token
        JWT->>DB: Persist blacklist record
        alt Token invalid, expired or already blacklisted
            JWT-->>API: TokenError (ignored)
        else Blacklist succeeds
            JWT-->>API: Revoked
        end
        API-->>Frontend: 200 {message: Logout successful}, clear cookie
    end
    Frontend->>Frontend: Clear in-memory access token and private query caches
```

## Alternative and error behavior

| Scenario | Observed behavior |
|---|---|
| Invalid phone at registration OTP request | The shared validator checks only `09` prefix and 11-character length; failure is a serializer 400. It does not check numeric characters. |
| Invalid/expired/missing CAPTCHA | Challenge is consumed/deleted if present; OTP is not created; send endpoint returns 400. |
| SMS provider failure | 502 response; OTP was already stored and remains until expiry or superseding send. |
| Invalid OTP | 400 during registration/reset verification; wrong attempt increments the row count. The fifth wrong attempt reaches the configured maximum. |
| Expired or reused OTP | Verification fails; registration uses the code once. Password-reset verification marks verified, rejects a repeated verify, then reset consumes it. |
| Rate limit exceeded | No DRF throttle is configured. OTP max attempts limits code guesses, not request rate; no application 429 is implemented. Infrastructure-level rate limits are unverified. |
| Unknown phone during registration | Registration can request a code for any syntactically accepted phone, but account is created only after a valid OTP. |
| Unknown phone during forgot-password request | 400 from serializer, revealing that no account exists for that phone. |
| CAPTCHA provider unavailable | Forgot-password with only an external token returns 503; when a local challenge is also supplied, `CaptchaService` falls back to local verification. |
| Unknown/inactive user or bad login credentials | 400 serializer error, not a distinct 401 response. |
| Missing/invalid/expired access JWT on protected route | JWT authentication plus `IsAuthenticated` rejects the request, normally with 401. No frontend refresh/retry behavior is verified. |
| Missing refresh cookie | Refresh returns 401; cookie is not explicitly cleared in this branch. |
| Invalid/expired/revoked refresh token | Refresh returns 401 and deletes the cookie. Logout ignores `TokenError`, returns 200, and clears cookie. |
| Concurrent refresh | No endpoint-level lock exists. Reuse of a token after successful rotation should be rejected by blacklist validation, but simultaneous-request outcome is untested/unverified. |
| Database failure | Views do not define a consistent custom database-error response; an unhandled failure may produce a server error. Exact response depends on runtime/error middleware. |

## Authentication API interactions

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
| `POST /change-password/request-otp/` | Protected | No body | Intended 200 `{message, phone}` | 401 unauthenticated; 400 when `request.user.phone` is empty (likely for the custom user field); 502 SMS failure. |

`POST /api/token/verify/` is a separate public SimpleJWT verification route; it accepts a token payload and returns 200 when valid, with invalid-token behavior handled by the serializer/DRF. Access and refresh tokens use HS256 signed by Django's `SECRET_KEY`. Redis is not used for OTP or token blacklist state in this configuration; OTP and SimpleJWT outstanding/blacklist records are database-backed.
