---
tags: [threadnest, backend, database]
---
# Data model

Defined in `backend/app/models.py`.

| Table | Holds | Notes |
| --- | --- | --- |
| `users` | Account, profile picture, `is_operator`, `is_private`, `email_verified_at` | The picture blob is deferred |
| `posts` | Title, content, `published`, `ever_published`, `hidden_at`, `comments_open` | `author_id` is nullable: nobody can edit a legacy post without an author |
| `likes` | One row per member and post | Composite key |
| `comments` | One level | Unique (`author_id`, `client_id`), so a retry adds one |
| `follows` | An **approved** follow | Composite key |
| `follow_requests` | A pending follow of a private account | Kept apart on purpose, see [Decisions](Decisions.md) |
| `activities` | [Activity](Activity.md) entries | |
| `post_photos` | [Photos](Photos.md) metadata | `post_id` is null until a post claims the photo |
| `account_tokens` | SHA-256 of emailed links | [Auth and sessions](Auth%20and%20sessions.md) |
| `rate_limits` | Fixed-window counters | No foreign key |
| `moderation_actions` | Audit log | Outlives the post and the operator (`SET NULL`) |

## Deleting an account

`delete_account` in `backend/app/routers/users.py`. Posts use `ON DELETE RESTRICT`, so code deletes them first; most other rows cascade. Two things have no cascade and need code:

- **Rate-limit keys.** Any new per-account or per-email key must be added to the list there.
- **Photo files.** They are deleted after the commit. A failure is only logged, because the rows are gone.

`backend/tests/test_account_deletion.py` sweeps every column that points at `users`.

## Migrations

- `backend/migrations/versions/NNNN_description.py` with `revision = "NNNN"`.
- Every model change needs one, with a working `downgrade()`, on both SQLite and PostgreSQL.
- `backend/tests/test_migrations.py` compares a fresh schema with the models. CI repeats the check on PostgreSQL.
- Three database roles: bootstrap, migration and app. The app role never gets DDL rights.
- Old and new API versions overlap during a rollout, so migrations must stay compatible with both. See [Deploys and AWS](Deploys%20and%20AWS.md).
