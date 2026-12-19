# Post Ownership Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Protect post writes by authenticated ownership and introduce explicit database migrations.

**Architecture:** Posts router reuses current-user authentication, with optional authentication for reads. Alembic owns schema changes; tests migrate isolated databases.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL, unittest/SQLite.

**Spec:** `docs/superpowers/specs/2026-12-18-post-ownership-design.md`

## Global Constraints

Preserve legacy rows without inventing authors. Authentication is required for writes. Only authors may modify posts. Drafts stay private. Keep existing response shapes and reject body-supplied ownership. Do not merge or push.

## Review Focus

- Another user's token cannot update/delete or read a draft.
- Legacy unassigned rows remain intact and cannot be claimed through API input.
- SQLite tests enforce foreign keys and run real migrations.
- Existing databases are not blindly stamped or rebuilt.
- New tests cover missing IDs, PostgreSQL integer overflow, latest ordering, and empty deletion bodies.

### Task 1: Migrations and model

- [x] Write migration preservation/constraint tests and observe failure.
- [x] Add Alembic config, environment, baseline, ownership migration, and model relationship.
- [x] Run migrations in isolated tests and verify schema matches models.

### Task 2: Authorization and router

- [x] Write two-user endpoint tests and observe failure.
- [x] Move endpoints, add optional-user dependency and explicit schemas, remove sample data and startup DDL.
- [x] Run all endpoint and migration tests; verify OpenAPI.

### Task 3: PostgreSQL and documentation

- [x] Exercise migrations on a temporary PostgreSQL schema and verify data preservation.
- [x] Verify the local baseline, apply migrations without resetting data, and verify preserved rows.
- [x] Update setup/API documentation; perform independent final review.

## Execution record

- User said “proceed”; existing feature scope and branch choice are authorized. Continue without another approval checkpoint.
- Preserve the user's existing uncommitted `.gitignore` memory exclusion.

- Tests initially failed as expected: 30 tests, 12 failing assertions and 9 errors before implementation.
- Final default suite: 40 discovered, 34 passed and 6 PostgreSQL tests skipped; opt-in PostgreSQL suite: all 6 passed. PostgreSQL tests use disposable schemas and cover schema/model agreement, preservation, rollback, restrictive foreign keys, and safe adoption.
- Added a failing test for changed legacy defaults, then enabled server-default comparison; it passes on SQLite and PostgreSQL.
- OpenAPI verified: write routes use Bearer authentication, response schemas expose author_id, and requests reject unexpected ownership fields.
- Independent final review: no material findings; reviewer independently reran the default suite successfully.
- Local PostgreSQL 18 database backed up privately before adoption. The PostgreSQL 17 dump tool was incompatible; the installed PostgreSQL 18 tool succeeded.
- Applied migration 0002 to the verified local baseline in a transaction, comparing every original user and post value before commit. Existing posts remain unassigned; no rows were removed or ownership invented.
- Read-only API smoke checks and Alembic schema-drift validation run after migration.
- Ruling: Published legacy posts remain readable but uneditable; unpublished legacy posts have no authenticated author and remain inaccessible through public reads. This preserves data without exposing drafts or guessing authors.

## CodeRabbit follow-up

- Confirmed Alembic metadata comparison misses absent/incorrect primary keys on both legacy tables. Added explicit reflected-key comparison before stamping or upgrading.
- Regression coverage includes absent, wrong-column, and composite keys on users and posts, with assertions that rejection preserves rows and does not stamp, upgrade, or add author_id.
- Added a cutover/recovery guide requiring all old handlers to stay off traffic, revision and build verification, author/draft checks, fail-closed recovery, and current backups for ownership mappings before any destructive downgrade.
- No changes to the already-applied migration history or development database are required for these fixes.
- Review-fix validation: default suite discovered 52 tests, with 40 passed and 12 opt-in PostgreSQL tests skipped; all 12 PostgreSQL tests passed separately in disposable schemas. Four primary-key cases were observed failing before the validation fix. Existing application data and applied migrations were not changed.
