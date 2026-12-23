---
tags: [threadnest, gotchas]
---
# Gotchas

**Code**
- SQLite's `now()` has whole seconds, so timestamps used in cursors are set in Python. See [Feeds and pagination](Feeds%20and%20pagination.md).
- Filtered SWR `mutate()` skips infinite lists. See [Frontend](Frontend.md).
- `/users/me/...` routes and `/users/{username}/...` share a prefix. "me" is too short to be a username, and list routes are spelled out so `/users/me/likes` still reaches history.
- `get_storage()` is cached. Tests clear it.
- `PUT /posts/{id}` without `photo_ids` keeps the photos; an empty list deletes them. See [Photos](Photos.md).

**Workflow**
- Stacked PRs don't retarget themselves and get no CI. Merge the bottom one, then retarget the next to `sprint/N`.
- Cherry-picking a fix to `main` makes the next `sprint/N` to `main` merge conflict. Merge `main` back into the sprint branch first, with a merge commit.
- `backend/docs/superpowers/` and `infra/aws/sprint-1-audit.md` are history, not current behavior.

**Hosted app**
- It sends no email: `SMTP_HOST` isn't set there.
- The first request after 5 quiet minutes is slower, because the free database sleeps.
- Migrations don't run on release. See [Deploys and AWS](Deploys%20and%20AWS.md).

**Known shortcuts** (`git grep "shortcut:"`)
- `activities.actor_id` has no index, so deleting an account scans the table.
- Expired `rate_limits` rows stay until their key is used again.
- The gateway trusts the first `X-Forwarded-For` value. Vercel sets it, but behind another proxy a client could forge it.
