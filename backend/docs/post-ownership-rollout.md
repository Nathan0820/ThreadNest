# Post ownership: rollout and recovery

These rules apply to every API instance and background process using the same
application database, including native and containerized deployments.

## Security boundary

Migration `0002` stores nullable post authorship. The database foreign key checks
that an author exists; it does not authorize an HTTP request or hide a draft.
Those restrictions are enforced by the ownership-aware API code.

The pre-ownership API reads unpublished posts without checking the caller and
allows unauthenticated edits and deletion. Never return that version to post
traffic against the live database once ownership is enabled. This includes old
workers left running during a rollout and old images restarted during recovery.
Serving even one request through an old instance can disclose a draft or modify
another author's post. Restarting the protected API afterward cannot reverse
that disclosure or restore overwritten/deleted data.

## Cutover checklist

1. Disable post traffic and stop every old API worker and process that can write
   posts. Drain in-flight requests. Keep traffic disabled throughout migration
   and validation; do not run mixed pre-ownership and ownership-aware versions.
2. Back up the complete database with a `pg_dump` version compatible with the
   PostgreSQL server. Keep the backup private and verify its restore procedure.
   Record the deployed application commit/image and current database revision.
3. From `backend/`, apply the appropriate migration path:
   - Fresh empty database: `venv/bin/python -m alembic upgrade head`.
   - Verified pre-Alembic database: `venv/bin/python -m scripts.adopt_legacy_database`.
   - Already versioned database: `venv/bin/python -m alembic upgrade head`.
   Prefix Python commands with `& ./` in PowerShell on macOS. Do not bypass a
   failed schema check by stamping a revision manually.
4. Check `venv/bin/python -m alembic current`. Expect `0002 (head)` for this
   release, or a later compatible revision that retains post ownership. Inspect
   failures before retrying. Application startup does not verify the revision.
5. Start only an ownership-aware build, keeping public traffic disabled. Verify
   the actual commit/image on every worker, not just the database revision.
   Use controlled test accounts to check: anonymous writes return 401, another
   author's published-post edits/deletes return 403, another author's draft
   reads return 404, and the author can read and modify their own post.
6. Enable traffic only after the revision, active builds, and authorization
   checks pass. Keep old replicas, jobs, and automatic rollback targets out of
   service. Existing published posts without authors remain public and
   uneditable; unassigned unpublished posts remain inaccessible through the API.

## Interrupted migration

Keep post traffic disabled. Check the actual database revision and schema before
restarting anything. PostgreSQL legacy adoption verifies, stamps, and upgrades in
a single transaction; a failed transaction should roll back, but inspect the
actual state instead of assuming completion. Retry the appropriate migration
only after its cause is fixed. Do not stamp an incompatible schema to force a
successful version check. Restore a verified backup if repair cannot be proved
safe, then validate the schema and ownership-aware API before enabling traffic.

## Application rollback

Prefer fixing the deployment or running another ownership-aware build compatible
with the current schema. Keep migration `0002` and its author mappings in place.
A database revision check alone does not make a pre-ownership API safe.

Do not use the pre-ownership API as the rollback target, even if migrations have
been reversed. Its old reads expose unpublished content and its old writes lack
caller/author checks. If no ownership-aware build can serve safely, retain
maintenance mode or keep post traffic disabled until one is available.

## Destructive schema downgrade

Downgrading `0002` removes `posts.author_id` and therefore every stored author
mapping. Upgrading afterward adds an empty nullable column; it does not restore
who owned existing posts. The migration preservation tests retain the original
legacy fields, not ownership through a downgrade.

For a deliberately planned downgrade, keep traffic disabled and first make a
current, consistent database backup that includes all existing posts and their
author mappings. A pre-upgrade backup cannot contain ownership created after
cutover. Verify how that current backup will be restored, including its matching
user records and post IDs. Do not guess authors or assign all historical posts
to a single account.

Before re-enabling service after recovery, restore and verify the correct
schema/data (including author mappings) and use only an ownership-aware API.
Keep traffic disabled while any of those checks remain unresolved.
