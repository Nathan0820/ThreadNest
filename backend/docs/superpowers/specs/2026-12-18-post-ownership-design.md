# Post ownership

User authorized implementation on `sprint-1/feat/post-ownership` after agreeing on the sprint branch workflow.

## Approach

Keep the modular monolith and existing routes, moving post endpoints to a Posts router. Add an indexed nullable `author_id` foreign key to users. New API posts always use the authenticated user's ID; existing posts remain unassigned rather than inventing ownership or deleting data. An unassigned post cannot be edited or deleted through the API. Non-null ownership for every row would require assigning historical authors without evidence, so it is deferred.

## Contract

- POST, PUT, and DELETE require a valid Bearer token (401 otherwise).
- POST assigns the author from authentication. Author IDs and other unexpected body fields are rejected with 422; clients cannot transfer ownership on PUT.
- PUT and DELETE return 403 for a published post belonging to another user or no user; missing posts return 404. Unpublished posts are visible only to their author; everyone else receives 404.
- Public list and latest endpoints return published posts only, ordered by created_at DESC then id DESC. Individual reads allow public posts or an authenticated owner's draft. Invalid supplied tokens return 401; absent tokens are allowed for reads.
- Preserve existing response envelopes: lists are arrays; create/get/update/latest return `{data: post}`; deletion returns empty 204. Explicit post schemas include nullable author_id, never author credentials.
- IDs must fit a positive PostgreSQL integer. Existing title/content fields and full-replacement PUT semantics remain.
- No pagination, author reassignment endpoint, account deletion, replies, or frontend work in this step.

## Database transition

Use Alembic: 0001 records the previous users/posts schema; 0002 adds nullable authorship, an index, and a restrictive foreign key. Fresh databases run upgrade head. Existing matching databases are verified before stamping 0001 and upgrading, retaining all rows. Remove automatic create_all from application startup. Tests run real migrations against isolated SQLite; additionally validate the upgrade on temporary PostgreSQL data before updating the local project database.

## Verification

Test authorization for two users and anonymous callers, spoofed/changed author IDs, legacy unassigned posts, draft visibility, missing/invalid IDs, empty responses, database-backed latest ordering, migration preservation and rollback, foreign-key enforcement, and existing registration/login regressions. Keep local memory and credentials ignored. No push or merge is authorized by this implementation step.
