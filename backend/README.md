# Threadnest API

A social network backend for short posts and conversations, built with FastAPI
and PostgreSQL, providing the API for the Threadnest web app.

## Architecture

This is a monolith: one FastAPI application deployed as a unit, using a shared
PostgreSQL database. Routers organize code inside the application; they are not
independently deployed microservices.

Registration (`POST /users`), login (`POST /login`), and current-user lookup
(`GET /users/me`) appear together under **Access Control** in the API docs.
Post writes require authentication, and only the author can edit or delete a post.

## Project structure

```text
backend/
├── app/
│   ├── main.py          # Application setup and router registration
│   ├── database.py      # Database engine and session dependency
│   ├── models.py        # User and Post database models
│   ├── schemas.py       # Request and response validation
│   ├── security.py      # Password hashing and JWT helpers
│   ├── dependencies.py  # Authenticated-user dependency
│   ├── storage.py       # Photo storage: S3, or a local folder
│   └── routers/
│       ├── auth.py      # Login
│       ├── users.py     # Registration and current-user lookup
│       ├── posts.py     # Member/personal feeds and author-protected writes
│       ├── photos.py    # Photo uploads, re-encoded before storage
│       └── health.py    # Process and database health checks
├── tests/               # Authentication, post authorization, and migration tests
├── migrations/          # Alembic schema history
├── scripts/             # Legacy adoption and cloud database bootstrap/migration
├── certs/               # Public RDS CA bundle for verified database TLS
├── alembic.ini
├── docs/                # Feature designs and implementation plans
├── .env.example         # Configuration template, without real credentials
├── requirements.txt
└── requirements-dev.txt
```

Shared models and schemas remain small and live in their current files. Database
schema changes are managed explicitly through Alembic.

## Run locally

For a containerized API and PostgreSQL, follow the [Docker guide](docs/docker.md)
from the repository root. The instructions below are for native Python setup.

Run all commands in this guide from `backend/`. From the repository root,
run `cd backend` first.

Use Python 3.12 and install dependencies into your virtual environment. On a fresh
clone, create the environment first with `python3 -m venv venv`.

Using zsh/bash on macOS or Linux:

```sh
venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Edit `.env` and set `DATABASE_URL` to your local PostgreSQL connection URL.
The project database is named `threadnest`; create it in PostgreSQL for a fresh
installation. Changing the database name in a URL alone does not rename an
existing database or transfer its data.
For a **fresh, empty database**, apply the migrations first:

```sh
venv/bin/python -m alembic upgrade head
```

For an **existing database created before Alembic**, use the adoption command
below instead. Then generate your signing key and start the API in the same terminal:

```sh
export JWT_SECRET_KEY="$(venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
venv/bin/python -m uvicorn app.main:app --reload
```

Using PowerShell on macOS, the equivalent commands are:

```powershell
& ./venv/bin/python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit DATABASE_URL in .env before starting the API.
# For a fresh empty database (see below for an existing database):
& ./venv/bin/python -m alembic upgrade head
$env:JWT_SECRET_KEY = (& ./venv/bin/python -c "import secrets; print(secrets.token_hex(32))")
& ./venv/bin/python -m uvicorn app.main:app --reload
```

Copy the example only for initial setup; keep an existing `.env`. On Windows,
use `venv/Scripts/python.exe` instead of `venv/bin/python`.

PostgreSQL must be running with the connection settings in `.env` or the
`DATABASE_URL` environment variable. Environment variables take precedence.
The app loads `.env` from the `backend/` directory automatically; real `.env` files
are ignored by Git.
Application startup does not create or alter tables. Run migrations before
starting the server after schema changes.
Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

The signing key must be randomly generated and at least 32 bytes. Generate it
once per environment and retain it securely across restarts; changing it
invalidates existing tokens. The export above sets it for the current shell.
Alternatively, store the generated value in the ignored `.env` file as
`JWT_SECRET_KEY=your-generated-value` to retain it across terminal sessions.
The API refuses to start without a valid `JWT_SECRET_KEY`; no real key is committed.

## Migrate an existing pre-Alembic database

Stop the API first and back up the database before schema changes. From `backend/`,
run this once for a database created by the earlier version of Threadnest:

```powershell
& ./venv/bin/python -m scripts.adopt_legacy_database
```

The script explicitly compares both tables' primary-key columns and verifies
tables, columns, types, defaults, and other supported constraints against the
previous schema before recording the baseline and applying the ownership migration.
It refuses incompatible or already-versioned databases. On PostgreSQL it locks
users/posts during the transition and applies the change in one transaction.
Existing rows retain their values; historical posts get `author_id: null`.
Those posts cannot be claimed, edited, or deleted through the API.

For subsequent updates, run `venv/bin/python -m alembic upgrade head` (prefix with
`& ./` in PowerShell). Inspect the current version with `venv/bin/python -m alembic current`.
See the [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
for background. Downgrading the ownership migration removes author relationships;
it is intended for controlled rollback, not normal operation. Re-upgrading does
not recover removed author mappings.

Before enabling traffic, follow the [post-ownership rollout and recovery
procedure](docs/post-ownership-rollout.md). Every instance serving post traffic
must enforce draft visibility and authenticated author-only writes. Do not run
pre-ownership API versions against the live database after cutover, including
during rollback: they can expose drafts and allow unauthenticated edits/deletes.
If an ownership-aware build cannot be restored, keep post traffic disabled.

## Register an account

Send `POST /users` with a JSON body:

```json
{
  "username": "alice_123",
  "email": "alice@example.com",
  "password": "a-long-example-password"
}
```

Success returns HTTP 201 with `id`, `username`, `email`, `email_verified` and `created_at`.
Passwords are stored as Argon2id hashes and never returned. Usernames and emails
are stored lowercase and must each be unique. A duplicate returns a generic
HTTP 409; invalid input returns HTTP 422 without echoing the submitted values.

Usernames allow 3–30 ASCII letters, digits, or underscores. Passwords allow
12–128 characters, must contain a non-whitespace character, and preserve spaces.

Hashing uses `pwdlib` with Argon2, following the
[FastAPI password-hashing guide](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/#install-pwdlib).
Each hash or check uses 64 MiB, so the API runs at most two at once. Others wait
up to 5 seconds, then get HTTP 503, and they release their database connection
before waiting. This keeps a burst of logins from exhausting the 512 MB ECS task,
the connection pool or the worker threads.

### Email verification

Registration also emails a verification link to `APP_ORIGIN/verify-email#token=…`.
The token rides in the URL fragment, so it never reaches a server log or a
`Referer` header. It works once and expires after 24 hours. Only its SHA-256 is
stored, in `account_tokens` (migration `0010`), and the rows go when the account
is deleted. Mail is sent after the response: a failed delivery is logged without
the body and never fails registration. Without `SMTP_HOST` nothing is sent.

- `POST /email-verification` with `{"token": "…"}` returns 204, or 400 for an
  unknown, used or expired link. It needs no sign-in, since the link may be
  opened on another device. The token is used up in one conditional `UPDATE`, so
  two concurrent requests can’t both succeed.
- `POST /users/me/verification` (signed in) sends a fresh link: 202, 409 once
  verified, 429 with `Retry-After` after 3 requests in 15 minutes.

Existing accounts start unverified. Verification never blocks sign-in.

### Password recovery

- `POST /password-recovery` with `{"email": "…"}` always returns the same 202
  body, whether the account exists, is unverified or is real. Only a verified
  address gets an email: a link to `APP_ORIGIN/reset-password#token=…` that works
  once and expires after 30 minutes. Mail goes out after the response, so timing
  reveals nothing either. Limited to 3 requests per email and 10 per client
  address (with `GATEWAY_SECRET`) in 15 minutes; then 429 with `Retry-After`.
- `POST /password-reset` with `{"token": "…", "password": "…"}` (same password
  rules as registration) returns 200 with the account’s `email` (the token
  proved the mailbox, and the web app uses it to sign straight in), or 400 for
  an unknown, used or expired link. Unknown tokens are rejected before any Argon2 work. The token is used up
  in one conditional `UPDATE`, so of two concurrent resets exactly one wins.
  The reset also cancels the account’s other open links and clears its failed
  sign-in count. The new hash changes the token’s `account` binding, so every
  earlier session gets 401.

Both routes are in the 422 handler’s scrub set, so errors never echo the token
or password.

The [Sprint 7 notes](docs/account-access.md) race 50 requests on one link in
Postgres (atomic update against read-then-write) and time recovery for real
and unknown emails.

## Log in and access your account

Send `POST /login` with JSON:

```json
{
  "email": "alice@example.com",
  "password": "a-long-example-password"
}
```

Success returns `access_token`, `token_type: "bearer"`, and `expires_in: 1800`.
The response disables caching. Login uses case-insensitive email matching and
preserves password whitespace. Unknown accounts and incorrect passwords return
the same HTTP 401 response; invalid inputs return HTTP 422 without echoing them.

Send the token in the header `Authorization: Bearer <access_token>` to call
`GET /users/me`. In `/docs`, call `/login`, copy `access_token`, click
**Authorize**, and paste the token into the Bearer field to try `/users/me`.
The response contains your ID, username, email, and account creation time.

Tokens are signed with HS256 using
[PyJWT](https://pyjwt.readthedocs.io/en/stable/usage.html). Verification checks
the signature, algorithm, expiration, issuer, audience, token type, and user ID.
An account binding ties the token to the original salted password hash.
Deleted accounts cannot use existing tokens, even if an ID is reused. Other invalid tokens return
HTTP 401 with a Bearer authentication challenge.

The frontend signs out by clearing its HttpOnly session cookie. The API has no
server-side token revocation or logout endpoint; a copied token remains valid
until expiry. Refresh tokens, email verification and recovery are not implemented yet. Tokens expire after 30 minutes; log in again to obtain one.

### Rate limits

Counters live in the `rate_limits` table (migration `0008`), one fixed window per
key, updated with a single atomic upsert so concurrent requests can't slip past a
limit and every API task shares the count (`app/rate_limits.py`).

| What | Key | Limit |
| --- | --- | --- |
| Sign-in | email | 5 attempts in 15 minutes; a successful sign-in clears it |
| Sign-in | browser address | 20 attempts in 15 minutes |
| Sign-up | browser address | 5 in an hour |
| Writes (posts, comments, likes, follows, history, picture, account deletion) | account | 60 a minute |

Over a limit the API answers `429` with `Retry-After` in seconds, and the gateway
turns it into “Please try again in N minutes.” Limits are counted before Argon2,
so throttled sign-ins cost no hashing. The API only sees the Next.js gateway's
address, so per-address limits apply only when `GATEWAY_SECRET` (at least 32
characters) is set on both sides; the gateway then sends `X-Client-Address` with
`X-Gateway-Secret`, and a request without the matching secret is never trusted.
The [Sprint 6 notes](docs/limits-and-operators.md) compare this with a
read-then-write counter and per-process memory.

### Profile pictures

Migration `0003` adds an optional picture ID and thumbnail to each user. Run
`alembic upgrade head` before starting the updated API. Existing users keep
their initial until they upload a picture. Downgrading removes saved pictures.

### Post photos

Migration `0012` adds `post_photos`. `POST /photos` takes one image as the raw
request body with `Content-Type` `image/jpeg`, `image/png` or `image/webp`, at
most 10 MB and 6,000 px per side (PNG and WebP also at most 8 megapixels), and answers `201` with `{"id", "width",
"height"}`. The API turns it upright from its EXIF orientation, flattens any
transparency onto white, shrinks it to 2,048 px on the long side and re-encodes
it as a JPEG with no EXIF, GPS, comment or ICC data. Only that JPEG is stored,
under `posts/<id>.jpg`. A wrong type gets `415`, a larger body `413`, and a file
that isn't a readable image of that type or is over the pixel limits `422`; none
of them store anything. A body that takes over 30 seconds gets `408`. If
storage fails the answer is `503` and no row is saved. Each account may upload
30 photos an hour, failed uploads included. A new photo belongs to no post; the uploader's photos that no
post claims within a day are deleted on their next upload. Photos are re-encoded
one at a time and at most four uploads, one per member, are held in memory; the
[upload notes](docs/photo-uploads.md) explain why.

Photos go to S3 when `MEDIA_BUCKET` is set (hosted, see the
[AWS guide](../infra/aws/README.md#add-photo-storage-to-the-existing-demo)) and to
the folder in `MEDIA_DIR` otherwise: `backend/media/` natively and the
`media_data` volume in Compose. Downgrading drops the rows; remove the files by
hand.

`POST /posts` and `PUT /posts/{id}` take `photo_ids`: up to 4 of your own
uploaded photos that no other post uses, in display order. A missing,
foreign, already used or repeated ID gets `422`. On an edit, leaving
`photo_ids` out keeps the current photos and a list replaces them; photos it
drops are deleted. Every post response carries `photos` (`id`, `width`,
`height`, `url`). Responses only ever include posts the viewer may read, so a
draft, a hidden post or a private account's post never reaches anyone else's
links. Each `url` works for 5 minutes and needs no sign-in, so treat it like
the photo itself: S3 presigned links when hosted, and
`/media/posts/<id>.jpg?expires=…&signature=…` (an HMAC with the JWT key) from
the local folder. Deleting a post deletes its files after the commit; if that
fails, the photo stays as an unclaimed row and the owner's next upload sweeps
it. Deleting an account deletes all of its files the same way, but a failure
there is only logged, because the rows are already gone.

### Likes

Migration `0004` adds a `likes` table with one row per member and post.
Existing posts start with no likes; downgrading removes every like.

Signed-in members call `PUT /posts/{id}/like` to like a post and
`DELETE /posts/{id}/like` to unlike it. Both are safe to repeat: liking twice
keeps one like, and unliking a post you never liked is fine. Both return the
post as `{"data": ...}`. Every post response includes `like_count` and
`liked_by_me` for the signed-in member. Drafts follow the usual rule, so only
their author can like them. Deleting a post or an account removes its likes.

### Comments

Migration `0005` adds a `comments` table and a `comments_open` flag on posts
(existing posts start open).

| Request | What it does |
| --- | --- |
| `GET /posts/{id}/comments` | Comments oldest first, 20 a page (`limit` up to 50, `cursor` as for feeds) |
| `POST /posts/{id}/comments` | `{"content", "client_id"}` adds a comment of 1–1,000 characters after trimming. Send the same `client_id` on a retry to get the first comment back instead of a second one. |
| `PUT /posts/{id}/comments/{comment_id}` | The comment's author edits it; sets `updated_at` |
| `DELETE /posts/{id}/comments/{comment_id}` | The comment's author removes it |
| `PUT /posts/{id}/comments-open` | The post's author closes or reopens comments with `{"open": false}` or `{"open": true}` |

Only signed-in members can read or write. Others get 403 on someone else's
comment, including the post's owner. Closed comments stay readable and their
authors can still delete them, but nobody can add or edit (409). Drafts take
no comments (409 for the author, 404 for everyone else). Post responses add
`comment_count` and `comments_open`. Deleting a post or an account removes its
comments.

### Private history

Each member can list and remove their own likes and comments, including on
posts that were unpublished and are now hidden from them. `post_title` is
`null` for those, so the history never reveals a hidden post.

| Request | What it does |
| --- | --- |
| `GET /users/me/likes` | My likes, newest first, 20 a page (`limit`, `cursor` as for feeds): `post_id`, `post_title`, `created_at` |
| `GET /users/me/comments` | My comments, newest first, the same fields plus `id` and `content` |
| `DELETE /users/me/likes/{post_id}` | Removes my like. Always 204, so it reveals nothing about the post. |
| `DELETE /users/me/comments/{comment_id}` | Removes my comment; 404 if it isn't mine |

Republishing a post brings back only the likes and comments that remain.

### Profiles

Signed-in members can read any member's profile. Guests get 401 and unknown
usernames 404. Usernames match case-insensitively.

| Request | What it does |
| --- | --- |
| `GET /users/{username}` | `username`, `picture_id`, `post_count` (published posts only), `follower_count`, `following_count`, and whether you follow them (`followed_by_me`) or they follow you (`follows_me`), whether the account is private (`is_private`) and whether your follow request is waiting (`requested_by_me`). Never the email. |
| `GET /users/{username}/posts` | That member's published posts, paged like `GET /posts`. Drafts never appear, even for their author. |
| `PUT /users/{username}/follow` | Follow, or on a private account send a follow request. Safe to repeat. Returns the profile. Following yourself is a 400. |
| `DELETE /users/{username}/follow` | Unfollow, or cancel a pending request. Safe to repeat. Returns the profile. |
| `PUT /users/me/privacy` | `{"private": true\|false}`. Returns your account. Going public turns every pending request into a follow. |
| `PUT /users/me/follow-requests/{username}` | Approve a request: 204, safe to repeat; 404 if there was none. |
| `DELETE /users/me/follow-requests/{username}` | Decline a request. 204, safe to repeat. |
| `DELETE /users/me/followers/{username}` | Remove a follower. 204, safe to repeat. |
| `GET /users/{username}/followers`, `/following` | Newest first, paged like feeds: `username`, `picture_id`, `followed_by_me`, `follows_me`. |

The `follows` table (migration `0006`) has a `(follower_id, followed_id)`
primary key, so each direction exists once, and a check constraint rejects
self-follows. The key also serves "who does X follow"; `ix_follows_followed_id`
serves "who follows X". Both foreign keys cascade, so deleting an account
removes its follows in both directions.

Private accounts (migration `0011`) keep pending requests in a separate
`follow_requests` table, so `follows` always means an approved follower and
counts, lists and the Following feed need no extra filter. Existing followers
stay when an account goes private. Approving deletes the request first, so of
two approvals at once only one adds the follow. A request shows in the owner's
Activity as `follow_request` and becomes `follow` when approved.

Members who aren't approved see a private account's name, picture and counts
only. Its posts leave their Home feed and `/posts/latest`, opening one (or its
comments, or liking it) is a 404 like a draft, and its profile posts and
Followers/Following lists return 403. Likes and comments they left earlier stay,
and their history shows them without the post's title. Operators can still open
any published post by ID for moderation. One expression, `readable_by()` in
`app/routers/posts.py`, decides this for every list. The [private account notes](docs/private-accounts.md)
compare five ways to write it on PostgreSQL.

`GET /posts/following` is the Following feed: published posts by the members
you follow, newest first and paged like `GET /posts`. Following nobody gives an
empty page. See [the feed query notes](docs/feed-pagination.md#sprint-4-following-feed).

Authenticated `PUT /users/me/picture` accepts a raw 256 × 256 JPEG up to
96 KiB. The API re-encodes it and returns a new `picture_id`. Public
`GET /users/pictures/{picture_id}` serves the current thumbnail. Posts include
`author_picture_id` so list queries can skip image bytes. Replacement,
authenticated `DELETE /users/me/picture` and account deletion invalidate the
previous URL.

### Activity records

Following someone, or liking or commenting on their post, adds an entry to
their Activity in the same transaction (the `activities` table, migration
`0007`). Repeats and retried comments add nothing, and acting on your own post
adds no entry. Unfollowing, unliking (also from private history) and deleting
the comment remove the entry. Every foreign key cascades, so deleting the post
or either account removes it too. `read_at` stays empty until the entry is
read; the migration backfills existing follows, likes and comments as already
read.

| Request | What it does |
| --- | --- |
| `GET /users/me/activity` | Your Activity, newest first, paged like `GET /posts`: `id`, `kind` (`follow`, `follow_request`, `like` or `comment`), `actor_username`, `actor_picture_id`, `followed_by_me` (for Follow back), `post_id`, `post_title`, `comment_content`, `created_at` and `read`. |
| `PUT /users/me/activity/{id}/read` | Mark one entry read. Safe to repeat. Another member's entry is a 404. |
| `GET /users/me/activity/unread` | `{"count": N}`: your unread entries that the list would show. |
| `PUT /users/me/activity/read` | Mark all as read, including entries hidden on drafted posts, so republishing doesn't bring back old news as new. Safe to repeat. |

Entries on a post moved to drafts are hidden, and come back if it's published
again. The filter runs before the page limit, so pages stay full. A page costs
two queries whatever its size: the entries with their actor, post and comment
joined in, and one for Follow back.

### Operators

An operator can hide and un-hide any published post with
`PUT /posts/{id}/hidden` and a body of `{"hidden": true|false, "reason": "..."}`
(reason 1–500 characters). Members get `403`. A hidden post is treated like a
draft for everyone except its author, who sees it flagged with `"hidden": true`,
and operators, who can still open it to review it. It drops out of feeds,
profiles, post counts, comments and Activity, and returns when un-hidden;
republishing doesn't undo a hide. Each change writes one `moderation_actions`
row (operator, post, action, reason, time) in the same transaction; repeating
the current state writes nothing. Audit rows survive deletion of the post or
the operator (their IDs become null). Migration `0009` adds the table,
`posts.hidden_at` and `users.is_operator`.

The flag can only be set from the command line, never through the API:

```sh
cd backend
venv/bin/python -m scripts.set_operator omar            # grant
venv/bin/python -m scripts.set_operator omar --revoke   # revoke
```

`GET /users/me` returns `is_operator`. `GET /moderation/actions` is the audit
log, newest first and paged like `GET /posts`: `id`, `action`, `reason`,
`created_at`, `operator_username`, `post_id`, `post_title`,
`post_author_username` and `post_hidden`. A post its author has since moved to
drafts or deleted shows no title. Members get `404`.

### Account deletion

Send an authenticated `POST /users/me/delete` with the current username and
password as JSON. The session selects the account. A username mismatch returns
409 to guard against a stale browser tab. Incorrect passwords return 403.
Success returns 204 after removing everything in one transaction: owned posts and
drafts (with every like, comment and activity on them), the member’s own likes,
comments, follows and follow requests in both directions, activity they caused or received, emailed
links (`account_tokens`), and their rate-limit counters (per account and per email,
so a new account with the same email starts fresh). Moderation records stay for the
audit log: the operator and post become empty. `tests/test_account_deletion.py`
checks every column that points at `users`, so a new table can’t be missed.
Deploying the new token format requires one sign-in for existing sessions.

## Posts and ownership

Authorize with your login token in `/docs`, then call `POST /posts` with:

```json
{
  "title": "My first post",
  "content": "Hello Threadnest!",
  "published": true
}
```

Titles allow 1–120 characters and content 1–2,000 characters. The API trims
surrounding whitespace first, so blank or oversized posts return 422 even when
they bypass the web app. Characters are Unicode code points, so an emoji such as 😀 counts
once. The web app's counter and checks count the same way.

The server assigns `author_id` from the signed-in user. Do not send `author_id`
or `owner_id`; unexpected fields return 422. You must be logged in to create,
replace (`PUT`), or delete a post. Only its author can update/delete it. PUT
replaces the editable fields, and DELETE returns an empty 204 response.

All post routes require a bearer token. Missing or invalid credentials return 401.
The list and latest endpoints return published posts only, newest first, using
ID as a tie-breaker. Sprint 2 adds opt-in pages to the list endpoints; see the
[feed page contract](docs/feed-pagination.md). `/posts/latest` now queries the database. An author can read
their draft through `GET /posts/{id}`. Other signed-in members receive 404.
Missing posts return 404, invalid credentials return 401, and attempts to edit or
delete another user's published post return 403. Responses include `author_id`
and `author_username`; the username may be null for legacy posts without an author.
Responses do not include the author's email or password hash;
list responses are pages, while individual/create/update/latest responses use
`{"data": ...}`. `GET /posts` returns pages of 20 (`limit` up to 50) as
`{items, next_cursor}`. `GET /posts/mine` pages the same way and adds
`published_total` and `draft_total`, your complete counts for any filter.

For your own collection, call authenticated `GET /posts/mine`. It returns only
your posts, including drafts. Filter with `?published=true` for published posts or
`?published=false` for drafts. Neither filter returns another account's posts.

Try two different accounts: create a post as the first, then authorize as the
second and try PUT/DELETE on its ID. Both requests should return 403.

## Health checks

- `GET /health/live` checks the API process without requiring a database query.
- `GET /health/ready` checks database connectivity with `SELECT 1`; a database
  failure returns a sanitized HTTP 503 without connection details.

See the [AWS guide](../infra/aws/README.md) for separate database roles, verified
TLS, and the manual ECS deployment process.

## Tests

```sh
venv/bin/python -m unittest discover -s tests -v
```

Default tests migrate fresh isolated SQLite databases and use a test-only signing
key. PostgreSQL integration tests are skipped by default. To test migrations
against the configured PostgreSQL server, run from PowerShell:

```powershell
$env:TEST_POSTGRES_MIGRATIONS = "1"
& ./venv/bin/python -m unittest tests.test_postgres_migrations -v
Remove-Item Env:TEST_POSTGRES_MIGRATIONS
```

These opt-in tests require permission to create/drop schemas and create disposable
schemas named `threadnest_test_*`, removed after each test. They do not change
existing application tables or rows.

## CI checks

See the [CI guide](docs/ci.md) for GitHub Actions triggers, check names, disposable
PostgreSQL/Compose testing, and how to reproduce failures locally.
