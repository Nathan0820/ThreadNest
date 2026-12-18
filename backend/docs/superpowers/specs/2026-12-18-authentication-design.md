# Step 2: Login and access tokens

## Purpose and approach

Build on the approved local accounts to authenticate API callers. Use JSON email/password login with signed JWT access tokens and FastAPI's HTTP Bearer support. Form-based OAuth2 login would make Swagger's login form automatic but adds a different request format; JSON matches the existing API. Server-side sessions would introduce session storage; short-lived access tokens fit this incremental API step.

## Contract

- `POST /login` accepts validated email and a 1–128 character password, preserving password whitespace and normalizing email exactly as registration does. Invalid fields return 422 without echoing inputs.
- Valid credentials return 200 with `access_token`, `token_type: bearer`, and `expires_in: 1800`, plus `Cache-Control: no-store` and `Pragma: no-cache`.
- Incorrect passwords and unknown accounts return identical 401 responses with `WWW-Authenticate: Bearer`. Verify a dummy Argon2 hash for unknown accounts to reduce obvious timing differences.
- Sign access tokens with HS256 and `JWT_SECRET_KEY` from the environment. Fail application startup clearly if the key is absent, blank, or shorter than 32 bytes; never generate a replacement key silently. The operator must supply a random key and retain it across restarts.
- Tokens identify the immutable user ID in `sub`, have `iat` and `exp` UTC timestamps, and carry fixed issuer, audience, and `token_type: access`. Verify signature, fixed algorithm, required claims, expiry, issuer, audience, and token type.
- `GET /users/me` requires `Authorization: Bearer <token>` and returns the existing `UserResponse`. Missing, malformed, expired, tampered, wrong-algorithm, wrong-purpose, or deleted-user tokens return generic 401 with `WWW-Authenticate: Bearer`.
- JWT subject validation rejects nonnumeric, nonpositive, and out-of-range PostgreSQL integer IDs without querying the database.

## Scope and validation

No schema changes, post ownership, refresh tokens, logout/revocation, recovery, or rate limiting in this step. Existing post behavior stays unchanged. A deleted user cannot use an outstanding token; otherwise tokens expire after 30 minutes. No writes to the developer's PostgreSQL database.

Use isolated SQLite endpoint tests for successful login and current-user retrieval, invalid credentials and inputs, token verification failures, user deletion, signing configuration, secret-free responses, and registration regressions. PostgreSQL integration remains a documented limitation.
