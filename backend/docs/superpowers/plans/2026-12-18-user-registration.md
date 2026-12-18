# User Registration Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add validated registration with hashed passwords and safe responses.

**Architecture:** A users router uses the existing SQLAlchemy dependency, a User model, and explicit request/response schemas. Table creation moves to application startup so importing the app does not connect to PostgreSQL and tests can supply an isolated database.

**Tech Stack:** FastAPI, SQLAlchemy, Pydantic, pwdlib with Argon2, unittest, SQLite for tests.

**Spec:** `docs/superpowers/specs/2026-12-18-user-registration-design.md`

## Global Constraints

- Usernames: 3–30 ASCII letters, digits, or underscores, stored lowercase.
- Email addresses: validated and stored lowercase; unique alongside usernames.
- Passwords: 12–128 characters, never trimmed, Argon2id hashed, excluded from responses.
- Return 201 on success, 422 on validation failure, generic 409 on account conflicts.
- Preserve post endpoint behavior and existing data; never use the development database for tests.

## Review Focus

- Case variants must conflict: test both identifiers.
- Password whitespace must remain significant: verify exact password and reject its stripped form.
- Duplicate insert races must roll back: simulate an insert after a uniqueness precheck.
- Validation errors must not echo plaintext passwords: inspect response bodies.
- Unrelated integrity failures must remain server errors: simulate a non-unique integrity failure.

### Task 1: Registration and application integration

**Files:** Modify `app/models.py`, `app/schemas.py`, `app/main.py`; create `app/security.py`, `app/routers/__init__.py`, `app/routers/users.py`, `tests/test_users.py`, `requirements.txt`, `requirements-dev.txt`, `README.md`.

**Interfaces:** `hash_password(password: str) -> str`, `verify_password(password: str, hashed_password: str) -> bool`; `UserCreate`, `UserResponse`; `POST /users` through `users.router`.

- [x] Write isolated SQLite endpoint tests for the contract and review focus above, plus model uniqueness and a root-route smoke test.
- [x] Run `venv/bin/python -m unittest discover -s tests -v`; confirm registration tests fail before implementation.
- [x] Add User model, schemas, hashing helpers, router, requirements, and usage documentation. Register the router; move table creation into lifespan and remove the unused raw connection loop so imports are safe.
- [x] Run the test suite, inspect generated OpenAPI, and review the changes against the spec.

## Execution record

- User authorized implementation with “ok go”; proceed in this workspace without another approval checkpoint.
- This directory has no Git repository; branch/worktree/commit steps do not apply.
- Initial tests failed during application import because table creation connected to PostgreSQL. Startup-only table creation removes that import side effect.
- Eight SQLite tests passed after implementation. One test assertion initially mistook `too_short` for an echoed password `short`; changing the sample to `tiny-secret` resolved the false match.
- Ruling: Reject all-whitespace passwords while preserving spaces in otherwise valid passwords, preventing accidental blank credentials.
- Ruling: Use the unique insert itself to detect conflicts instead of a precheck; uniqueness constraints cover concurrent duplicate attempts. Tests simulate a uniqueness failure at commit and verify rollback.
- PostgreSQL-specific behavior is not integration-tested; no development database data was modified.
- Final independent review: no actionable findings in approved scope; reviewer also ran all eight tests successfully.
