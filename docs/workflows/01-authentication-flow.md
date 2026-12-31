# Authentication workflows

## Registration OTP and account creation

Registration is phone-based but final authentication is password-based. OTP sends require a CAPTCHA; OTP is then sent through SMS.IR. Registration is a separate request that validates the code and creates the account. `accounts.signals.create_user_profile` runs as a `post_save` signal inside the User save and creates the one-to-one profile before the save returns. The registration response does not issue JWTs; the new account must call login separately.

The shared phone validator only checks that the value starts with `09` and has length 11; it does not check that all 11 characters are digits or normalize alternate formats. Registration, OTP send, forgot-password, and reset serializers use that validator. The database enforces uniqueness on the stored phone string.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant Captcha as CAPTCHA store
    participant Signal as Signal Handler (accounts.signals)
    participant DB as PostgreSQL
    participant SMS as SMS.IR

    User->>Frontend: Enter phone and solve CAPTCHA
    Frontend->>API: GET /api/accounts/captcha/ or CAPTCHA package endpoint
    API-->>Frontend: challenge key/image
    Frontend->>API: POST /api/accounts/send-otp/ {phone,captcha_key,captcha_value}
    API->>Captcha: verify and consume challenge
    alt challenge invalid/expired
        API-->>Frontend: 400 validation error
    else challenge valid
        API->>DB: invalidate prior unused OTP, insert registration OTP
        API->>SMS: send verify code
        alt provider error
            API-->>Frontend: 502 SMS failure
        else sent
            API-->>Frontend: 200 OTP sent
        end
    end
    Frontend->>API: POST /api/accounts/register/ {phone,otp,password,confirm_password}
    API->>DB: lock/read latest OTP, check expiry, attempts, code
    alt OTP/password invalid
        API-->>Frontend: 400 validation error
    else valid
        API->>DB: INSERT User (phone verified)
        DB-->>API: User row inserted
        API->>Signal: post_save(User, created=True) (synchronous, inside save())
        Signal->>DB: INSERT Profile
        DB-->>Signal: Profile row inserted
        Signal-->>API: Signal execution completed
        API->>DB: COMMIT (when no outer transaction defers it)
        API-->>Frontend: 201 user id, phone_number, display_name
    end
```

`OTPService` generates a six-digit code with Python's `secrets` module and stores it in the database with the configured five-minute expiry. A new code marks earlier unused codes for the same destination/purpose used. Verification locks the latest matching row and increments `attempt_count` after a wrong code; the configured limit is five. It checks used/expired/attempt-limit state before comparing the code. On a correct registration code it marks the row used immediately, during serializer validation and before password confirmation/account creation. OTP values are stored as plain `code` field values in this implementation. The model also declares login, email/phone verification, and `password_reset` purposes, but the inspected HTTP flows use registration and `forgot_password`.

The CAPTCHA service locks and deletes a challenge after checking it, including when the answer is wrong or the challenge has expired; each challenge can be attempted once. The endpoint creates the OTP before calling SMS.IR. If delivery fails, it returns 502 but leaves that OTP row stored until expiry or until a later send invalidates it. The next send invalidates unused OTPs only for the same destination and purpose. The DRF configuration has no request throttling classes, so no application-level rate limit is defined here for OTP sends or password verification.

Registration calls OTP verification from serializer validation, and successful registration verification marks the OTP used before password confirmation is checked and before the user row is created. Therefore, a password mismatch or later account-creation failure can consume an otherwise valid registration OTP. Registration passwords require at least eight characters with lowercase, uppercase, numeric, and special characters. The reset-password serializer checks matching values and a minimum length of eight, but does not apply that same character-class rule or call Django's `validate_password()`.

## Login, refresh, and logout

```mermaid
sequenceDiagram
    actor User
    participant Frontend as KarBoard web frontend (React SPA)
    participant API as Django API
    participant DB as PostgreSQL / SimpleJWT blacklist

    User->>Frontend: Sign in or continue using the app
    Frontend->>API: POST /api/accounts/login/ {phone,password}
    API->>DB: authenticate and load active user
    alt invalid credentials or inactive account
        API-->>Frontend: 400 serializer error
    else valid
        API->>DB: create refresh token
        API-->>Frontend: 200 {message,access} + HttpOnly refresh cookie
    end
    Frontend->>API: Protected request with Authorization: Bearer access
    API->>DB: resolve JWT user
    API-->>Frontend: protected response or 401
    Frontend->>API: POST /api/accounts/refresh/ with refresh cookie
    alt cookie absent or token invalid/expired
        API-->>Frontend: 401, invalid-token response clears cookie
    else valid
        API->>DB: rotate refresh and blacklist old token
        API-->>Frontend: 200 {access} + replacement cookie
    end
    Frontend->>API: POST /api/accounts/logout/ with cookie if available
    API->>DB: blacklist parseable refresh token
    API-->>Frontend: 200 and delete refresh cookie
```

The default access lifetime is 15 minutes and refresh lifetime seven days. SimpleJWT uses HS256 and the Django secret key. Refresh/logout do not require an access token. Logout returns success even if the cookie is absent or invalid. The frontend retries the original request once after a successful refresh.

## Password recovery and password-change OTP

`POST /api/accounts/password/forgot/` accepts a valid phone for an existing account and sends an OTP with purpose `forgot_password`. Like registration, it requires a CAPTCHA: `ForgotPasswordSerializer` requires either `captcha_key` + `captcha_value` or a `captcha_token`, and rejects requests with neither (400). `ForgotPasswordView` then calls `CaptchaService.verify`; an invalid or expired challenge returns 400, and an unavailable external provider with no local fallback returns 503. Its serializer returns a validation error when the phone is unknown, so the endpoint reveals whether an account exists. `POST /api/accounts/password/verify-otp/` verifies it and sets `is_verified`/`verified_at` without consuming it; a second verification attempt on an already-verified OTP is rejected. `POST /api/accounts/password/reset/` locks the latest verified, unused OTP and user, checks the verified time is within five minutes, changes the password, and marks the OTP used. Since the reset check uses `verified_at` rather than rechecking the original `expires_at`, a code verified near its original expiry can remain reset-eligible for up to another five minutes after verification.

The reset handler does not explicitly blacklist existing refresh tokens or revoke already-issued access tokens. Token validity therefore follows the normal configured expiry/blacklist behavior after a password reset; there is no password-change revocation hook in this path.

`POST /api/accounts/change-password/request-otp/` requires JWT but reads `request.user.phone`. The custom `User` model defines `phone_number`, not `phone`; therefore the inspected handler appears to return “No phone number is registered” for normal users. It reuses purpose `forgot_password`, while no separate authenticated change-password completion endpoint is defined. Treat this as a likely implementation defect pending runtime confirmation.

## Failure and security behavior

- Missing/invalid/expired registration OTP, mismatch, or exhausted attempts are validation errors; an SMS provider failure becomes HTTP 502.
- Forgot-password requires a CAPTCHA: a missing or incorrect challenge returns 400, and an unavailable external CAPTCHA provider with no local fallback returns 503.
- Login invalid credentials and disabled account are serializer validation failures (HTTP 400), not distinct 401 responses.
- Refresh returns 401 if no cookie exists; an invalid/expired token clears the refresh cookie. Token verification is separately available at `/api/token/verify/`.
- The refresh cookie is HttpOnly, SameSite=Lax, and Secure only when `DEBUG` is false. The custom cookie endpoints do not add a CSRF-token check of their own. Review actual deployment host/origin behavior separately.
- Access tokens are bearer credentials sent in the Authorization header. The frontend (`Bored-ir/Frontend`) keeps the access token only in memory.
