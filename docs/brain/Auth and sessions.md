---
tags: [threadnest, backend, security]
---
# Auth and sessions

Code: `backend/app/security.py`, `backend/app/dependencies.py`, `backend/app/account_tokens.py`, `backend/app/routers/auth.py`.

## Access tokens
- HS256 JWT, 30 minutes, held only in the [Gateway](Gateway.md)'s HttpOnly cookie.
- Each token carries an `account` binding: an HMAC of the password hash. A password reset, account deletion or reused ID therefore ends every old session, with no session table.
- A bad `Authorization` header is a 401. It never falls back to anonymous.
- The API refuses to start without a `JWT_SECRET_KEY` of at least 32 bytes.

## Passwords
- Argon2, at most 2 hashes at once: each takes 64 MiB and the hosted task has 512 MB. Waiting more than 5 seconds gives a 503.
- Sign-in with an unknown email still verifies a dummy hash, so timing doesn't reveal accounts.
- Don't hold a database connection while hashing: call `db.rollback()` first, as sign-in, reset and deletion do.

## Emailed links
- Verification lasts 24 hours, reset 30 minutes. Each works once, spent by one atomic `UPDATE … RETURNING`.
- Only the SHA-256 is stored. The raw token travels in the URL fragment (`#token=`), which never reaches a server log.
- Recovery always answers the same 202, and only emails verified addresses.
- Being unverified shows a banner. It doesn't block sign-in.

Validation errors never echo the input, on any route: the 422 handler in `backend/app/main.py` keeps only the type, field and message.

Sign-in limits: [Moderation and rate limits](Moderation%20and%20rate%20limits.md). More: `backend/docs/account-access.md`.
