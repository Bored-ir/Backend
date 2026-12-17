# Frontend and backend integration

## Evidence boundary

The accessible KarBoard workspace contains this backend repository only. A search of the parent project directory found no frontend package manifest, source tree, or frontend Compose service. The configured `FRONTEND_URL` (`http://localhost:3000` by default) and invite URL shape are backend configuration/contracts; they do not establish a React implementation or any particular client behavior. Token storage, routing, refresh interceptors, retry behavior, UI loading/error states, and visibility controls are **unverified**.

## Verified HTTP contract

The API root is `/api/`; app routes are included by `config/urls.py`. DRF defaults to `core.authentication.LoggingJWTAuthentication` and `IsAuthenticated`. Views opt into `AllowAny` for registration, OTP sending, login, password reset, refresh, logout, token verification, schema/docs, and health routes as defined in code. Authenticated API calls use `Authorization: Bearer <access JWT>`.

The access token lifetime is 15 minutes. The login response contains `message` and `access`. A refresh JWT is set as the `refresh` cookie with `HttpOnly`, `SameSite=Lax`, a seven-day `Max-Age`, and path `/api/accounts/`; `Secure` is `not DEBUG`. Refresh reads this cookie and returns a new access token; SimpleJWT is configured for refresh rotation and blacklisting. Logout blacklists the cookie token when parseable and deletes the cookie. The custom refresh and logout views disable authentication classes and allow anonymous requests.

`core.middleware.request_logging_middleware` generates the request ID server-side, records route/status/duration context, and returns `X-Request-ID`. It does not log request bodies. Django's CSRF middleware is configured, but the refresh-cookie and logout API views do not implement a separate CSRF token check; frontend deployment behavior and cross-origin policy are not verifiable here. `CSRF_TRUSTED_ORIGINS` lists the configured production API and frontend origins. Cookie `SameSite=Lax` is explicitly configured.

## Important route groups

| Prefix | Verified purpose |
|---|---|
| `/api/accounts/` | OTP/register/login/logout/refresh; profile, member profile, avatar/resume; password recovery/change OTP; CAPTCHA. |
| `/api/boards/` | Board/workspace/card/list/member/invitation/notification/activity/reminder/export APIs. |
| `/api/retrospectives/` | Sprint retrospectives, lists, entries, review, reaction, and reorder operations. |
| `/api/burndown/` | Board burndown reads, entry writes, access-state management, and CSV export. |
| `/api/health/` | Health endpoint. |
| `/api/schema/`, `/api/docs/`, `/api/redoc/` | OpenAPI schema, Swagger UI, and ReDoc. |
| `/api/token/verify/` | JWT validity check. |
| `/captcha/` and `/api/accounts/captcha/` | CAPTCHA package route and a custom CAPTCHA view. |

## Payload and file behavior

The backend declares DRF serializers and OpenAPI response descriptions. Profile avatar and resume, board background, and card attachment models use Django `FileField`/`ImageField` under `MEDIA_ROOT`; Compose mounts `/app/media` on `media_data`. Card download is an authenticated backend endpoint. No cloud object store or CDN is configured in this repository. The exact frontend multipart construction, download handling, and preview behavior are unverified.

The backend returns JSON for typical APIs; exports include board JSON and a UTF-8 CSV burndown download. Board invite links are generated as `${FRONTEND_URL}/invite/<url-encoded-secret>` and accepted by `POST /api/boards/invite-links/<token>/accept/` after authentication.

Resume uploads accept PDF, DOC, or DOCX and are limited to 10 MB by `ResumeUpdateSerializer`; board backgrounds accept JPEG, PNG, GIF, or WEBP up to 10 MB. Card attachment upload accepts 1–10 files, at most 10 MB each and 50 MB aggregate request size. The serializer and view define upload constraints; no frontend-side validation can be confirmed. Member profile responses intentionally omit phone number and require a board shared between viewer and profile subject; that response also includes the subject's public boards as a separate collection.

## Frontend verification checklist

When a frontend checkout becomes available, inspect its router and API base URL, auth state persistence, `withCredentials` behavior for `/api/accounts/refresh/`, concurrent 401 handling, logout cleanup, registration/OTP views, invitation notification and link screens, file upload/download code, and board permission-based UI. Do not infer these behaviors from the backend contract.
