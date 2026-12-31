# ADR 002: Short-lived access JWT and refresh JWT cookie

- **Status:** Observed in current source
- **Evidence:** `config/settings.py`, `accounts/views/login.py`, `accounts/views/token.py`, `accounts/views/logout.py`

## Observed decision

Login returns a 15-minute access JWT in JSON and sets a seven-day refresh JWT in an HttpOnly `refresh` cookie. The cookie is scoped to `/api/accounts/`, uses `SameSite=Lax`, and is Secure outside DEBUG. Refresh rotation and post-rotation blacklisting are enabled. Logout attempts to blacklist the cookie token and clears it.

## Consequences and boundaries

JavaScript cannot read the refresh cookie, while API requests need the access JWT in a Bearer header. The separate frontend (`Bored-ir/Frontend`) sends the cookie on refresh requests with `credentials: include`, keeps the access token only in memory, and coordinates a single refresh with one retry on 401. Refresh and logout allow anonymous requests and read credentials from cookies. No separate CSRF token exchange is present in those views; deployment policy should be reviewed alongside cookie and origin configuration.
