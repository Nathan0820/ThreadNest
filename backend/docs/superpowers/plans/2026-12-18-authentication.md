# Authentication Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add login, expiring signed access tokens, and authenticated current-user lookup.

**Architecture:** Extend security helpers, add an authentication dependency and login router, reuse User and UserResponse. Validate signing configuration at startup; isolate all endpoint tests with a test signing key and SQLite.

**Tech Stack:** Existing FastAPI/SQLAlchemy/Pydantic/pwdlib plus PyJWT and unittest.

**Spec:** `docs/superpowers/specs/2026-12-18-authentication-design.md`

## Global Constraints

- JSON login by email; preserve password whitespace and normalize email as registration does.
- HS256 only, 30-minute expiry, required issuer/audience/subject/time/token-type claims.
- Environment signing key of at least 32 bytes; clear startup failure for invalid configuration.
- Generic 401 with Bearer challenge; redact inputs on login validation errors.
- No developer database writes or changes to existing post behavior.

## Review Focus

- Unknown account follows password verification path; test dummy verification.
- No password, hash, or key in login/current-user responses or validation errors.
- Numeric subject overflow returns 401 instead of a database failure.
- Deleted accounts cannot authenticate with otherwise valid tokens.
- Startup rejects absent, short, and blank signing keys before database access.

### Task 1: Login and token authentication

**Files:** Extend `app/security.py`, `app/schemas.py`, `app/main.py`, `app/routers/users.py`; add `app/dependencies.py`, `app/routers/auth.py`, `tests/test_auth.py`; update registration test startup, requirements and README.

**Interfaces:** `create_access_token(user_id: int) -> str`, `decode_access_token(token: str) -> int`, `get_jwt_secret() -> str`; dependency `get_current_user(...) -> User`; schemas `UserLogin` and `TokenResponse`.

- [x] Add isolated endpoint tests for the contract and review focus; supply a test-only key to existing registration tests.
- [x] Run `venv/bin/python -m unittest discover -s tests -v` and confirm authentication tests fail before implementation.
- [x] Implement security helpers, dependency, routes and startup validation; add PyJWT and usage instructions.
- [x] Run all tests, verify OpenAPI Bearer security and response fields, and review against the spec.

## Execution record

- User authorized the next milestone with “ok move on to next”; proceed without another approval checkpoint.
- No Git repository is present, so branch/worktree/commit procedures do not apply.
- Initial run: existing eight registration tests passed; new authentication tests failed because routes and key validation did not exist (38 failing assertions and one missing-module error).
- Implemented JSON login, a reusable current-user dependency, required-claim JWT verification, signing-key startup checks, and redacted login validation errors.
- Verification: all 19 tests passed; OpenAPI confirms the login response contract and HTTP Bearer protection on `/users/me`.
- PostgreSQL integration remains untested; tests use in-memory SQLite and do not modify developer data.
- Independent final review found no actionable issues in scope and independently reran all 19 tests successfully.
