# CLAUDE.md

Guidance for Claude Code when working in this repository. `README.md` is the
user-facing overview; this file covers how the code works and the rules to follow
when changing it.

## What Threadnest is

A members-only short-post social app (like Threads). It has two deployables:

- **`backend/`**: a FastAPI monolith (Python 3.12, SQLAlchemy 2, Alembic, PostgreSQL).
  It holds **all business rules and authorization**.
- **`frontend/`**: a Next.js 16 App Router app (React 19, TypeScript, Tailwind 4,
  shadcn/ui on Radix, SWR, zod). It handles presentation, plus a **server-side
  gateway** under `src/app/api/**` that holds the browser session and forwards a
  fixed set of operations to FastAPI.

The app has no microservices, queues or Redis. Search is not built yet;
likes, comments, profiles, following and Activity are (see `docs/product/sprints.md`). Post lists are paged
with a cursor (`backend/docs/feed-pagination.md`).

## Commands

From the repo root unless noted otherwise.

```sh
# Local stack: Postgres + migration job + API on 127.0.0.1:8001
python3 scripts/setup_docker_env.py          # creates the ignored root .env (keeps an existing one)
docker compose up --build --detach --wait
docker compose down

# Backend tests (SQLite, isolated; Postgres tests skipped unless opted in)
backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
cd backend && venv/bin/python -m unittest tests.test_posts -v                 # single module (run from backend/)
cd backend && TEST_POSTGRES_MIGRATIONS=1 venv/bin/python -m unittest tests.test_postgres_migrations -v

# Frontend (from frontend/)
npm run dev            # http://localhost:3000, talks to API_BASE_URL (default http://127.0.0.1:8001)
npm run lint && npm run typecheck && npm run format:check && npm run build
npm run test:e2e       # Playwright: starts its own API on :8012 and Next on :3100; stop `npm run dev` first
```

The Python code is linted with Ruff (the repo has a `.ruff_cache`).

## Backend architecture (`backend/app`)

- `main.py` builds the app and includes the routers `health`, `users`, `pictures`,
  `auth`, `posts`, `photos`, `comments`, `history`, `activity` and `moderation`. At startup it calls `get_jwt_secret()`, so the API **refuses to
  start without `JWT_SECRET_KEY` of at least 32 bytes**. For `/users`, `/login`, `/email-verification`, `/password-recovery`,
  `/password-reset` and
  `/users/me/delete`, a custom 422 handler removes the echoed input so passwords
  never appear in error bodies. Add any new credential-bearing route to that set.
- `database.py` picks the connection from `DATABASE_URL`, or from `DB_HOST`/`DB_USER`/
  `DB_PORT`/`DB_NAME` with the password in `PGPASSWORD` (the ECS setup), or falls
  back to local `threadnest`. Postgres connections have a 5 s statement timeout.
- `security.py` hashes passwords with Argon2 (pwdlib) and issues HS256 JWTs (30 min,
  iss/aud `social-api`, `token_type=access`). Each token carries an **`account`
  binding**, an HMAC of the user's password hash, so tokens die when the account
  is deleted or a numeric ID is reused. Login on an unknown email checks
  `DUMMY_PASSWORD_HASH` anyway so response timing doesn't reveal which emails exist.
- `rate_limits.py`: Postgres-backed fixed-window limits. Write routes depend on
  `limit_writes` instead of `get_current_user`; login and registration call `hit()`.
  A 429 carries `Retry-After`.
- `storage.py`: post photos live in S3 when `MEDIA_BUCKET` is set, otherwise in the
  `MEDIA_DIR` folder. Routes get it through `Depends(get_storage)`, which tests override
  with a temporary `LocalStorage`. `routers/photos.py` re-encodes every upload to a
  metadata-free JPEG before it is stored; never store or serve the original bytes.
  Photo links come only from `with_counts()`, so pass it nothing the viewer may not read.
  Hosted, the API's only AWS access is `ApiTaskRole` in `infra/aws/tasks.json`; its policy
  must match `photo_policy()` in `scripts/release_aws.py` or the release refuses to run.
- `dependencies.py`: `get_current_user` and `get_optional_user`. If an
  `Authorization` header is present but invalid, the request gets a 401; the
  dependency never falls back to anonymous.
- `models.py` has four tables. `User` stores the username, email, Argon2 hash,
  optional `picture_id` and a deferred `picture` blob. `Post` stores the title,
  content, `published` flag and a nullable `author_id` FK with `ON DELETE RESTRICT`.
  Legacy posts may have no author, and nobody can edit those. `Like` has a
  composite (`user_id`, `post_id`) key and cascades when either side is deleted.
  `Comment` is one level deep, cascades the same way and is unique per
  (`author_id`, `client_id`), so a retried submission creates one comment.
  `Post.comments_open` lets the author close comments. Post responses carry
  `like_count`, `liked_by_me` and `comment_count` from one grouped query each
  per response (`with_counts()`); likes and comments are written with
  `insert_once()` (`INSERT … ON CONFLICT DO NOTHING`).
- Visibility rules (`routers/posts.py`):
  - **Every post read needs authentication.**
  - A draft (`published=false`) is visible only to its author. Everyone else gets
    a **404, not a 403**.
  - Only the author can mutate a post (403 otherwise).
  - Use `visible_post()`/`require_author()`, and `selectinload(Post.author)` to
    avoid N+1 queries.
  - Unpublishing hides a post's likes and comments with it; republishing brings
    back the ones that remain. Members remove their own likes and comments
    through `routers/history.py` (`/users/me/likes`, `/users/me/comments`),
    which never shows a hidden post's title.
  - Responses expose `author_username`/`author_picture_id`, never the email.
  - Filter what other members may see with `readable_by(viewer)` in
    `routers/posts.py`: `Post.listed` (published and not hidden by an
    operator) and an author who is the viewer, public or followed by the viewer
    (private accounts, P11). Never filter on `Post.published` alone. A private
    account's profile posts and Followers/Following lists go through
    `require_access()` (403 for members who aren't approved). Operators
    (`users.is_operator`, set only by `scripts/set_operator.py`) hide posts
    through `PUT /posts/{id}/hidden`; each change adds a `moderation_actions` row.
- Profile pictures (`routers/pictures.py`): the browser crops images to a 256×256
  JPEG. The backend accepts only `image/jpeg` of 96 KB or less at exactly 256×256,
  re-encodes it with Pillow to strip metadata, and stores it in Postgres under a
  fresh `uuid4().hex` `picture_id`. `GET` is public; replacing or removing requires
  authentication.
- Account deletion (`POST /users/me/delete`) requires a username and password. It
  removes the user and all of their posts in one transaction.

### Migrations

- Alembic revisions live in `backend/migrations/versions/` and are named
  `NNNN_description.py` with `revision = "NNNN"`. The newest is `0012`.
- **Every model change needs a new migration** with a working `downgrade()`.
  `test_migrations.py` checks that a fresh schema matches the models, and CI runs
  a schema-drift check against Postgres.
- The tests build their schema by running the migrations (`tests/base.py`
  upgrades to `head` on in-memory SQLite with foreign keys ON). Migrations must
  work on **both SQLite and Postgres**.
- `backend/scripts/` holds the bootstrap, migrate and adopt-legacy-DB tasks used by
  Docker and ECS. They use three separate DB roles (bootstrap/master, migration,
  app). Never give the app role DDL rights.

### Backend tests

Tests are `unittest` classes that subclass `tests.base.ApiTestCase`. That class
gives each test a fresh migrated SQLite database, a `TestClient` with `get_db`
overridden, and a test signing key. Use stdlib `unittest`/`unittest.mock`, not pytest.
Several tests (`test_cd.py`, `test_frontend_cd.py`, `test_docker_smoke.py`) exercise
the deployment scripts in `scripts/`. Patch `os.environ` in those tests so they don't
inherit GitHub runner context.

## Frontend architecture (`frontend/src`)

**Read `frontend/AGENTS.md` first.** This Next.js version has breaking changes
compared with older releases. Check `node_modules/next/dist/docs/` before using
Next APIs.

- **Session model:** the JWT lives only in the HttpOnly `threadnest_session` cookie
  (SameSite=Lax, Secure in production, max 30 min). It is never returned to
  client JS and never kept in localStorage.
- **Gateway rules** (`lib/server/api.ts`, `server-only`). Every route handler in
  `app/api/**` follows this pattern:
  1. For mutations, call `assertSameOrigin(request)`. It checks for an exact
     `Origin` match against `APP_ORIGIN`, or against the request's real `Host`
     when running locally, and rejects `Sec-Fetch-Site: cross-site`.
  2. Get the token with `requiredToken()`.
  3. Parse the body with `readBody(request, zodSchema)`, which requires JSON, caps
     the body at 16 KB and runs zod `.strict()` validation from `lib/validation.ts`.
     For binary bodies, use `readBytes`.
  4. Call FastAPI through `backend()`/`backendResponse()`. These enforce no-store
     caching, `redirect: "error"`, a 10 s timeout and a validated `API_BASE_URL`,
     and map errors to friendly messages.
  5. Return with `json()` (no-store). In the `catch`, return
     `errorResponse(error, true)`, which clears the cookie on a 401.
  6. Validate path IDs with `postId()`.
- Client code calls only same-origin `/api/*` through `lib/client-api.ts`
  (`clientRequest`) and SWR. Clear the SWR cache on sign-in and sign-out.
- `getSession()` is a React `cache()`d server helper used by pages.
- **UI design:** every signed-in screen and the sign-in pages follow `docs/design/` ("The Reading Desk"). Look at `docs/design/screens/*.png` and read `docs/design/README.md` before building or restyling UI, including features from later sprints. It overrides the app sections of `DESIGN.md`. The landing page keeps its own design.
- `components/ui/*` are shadcn-generated files; prefer composing them over editing
  them. Theming uses `next-themes` (Light/Dark/System).
- User-facing copy uses curly apostrophes (’) and short, friendly sentences.
- `frontend/scripts/test-backend.py` runs the isolated migrated API that Playwright
  tests against.

## CI/CD and infrastructure

- `.github/workflows/ci.yml` runs on PRs into `main`/`sprint/**`, on pushes to those
  branches, and on manual dispatch. It has four checks: backend + Postgres
  migrations, Docker/Compose smoke, AWS CloudFormation validation (cfn-lint +
  guard rules in `infra/aws/security.guard`), and frontend lint/build/types/Playwright.
- **Pushes to the current release branch (`sprint/8`) also deploy.** It moves to the next `sprint/N` only when a sprint closes. The tested image goes to ECR, migrations run,
  the ECS Fargate service is updated (Singapore, `ap-southeast-1`), and then the
  tested Next.js bundle is deployed to Amplify Gen 3 (Tokyo, `ap-northeast-1`).
  Deploys authenticate through GitHub OIDC and use no static keys. The deploy
  logic lives in `scripts/release_aws.py` and `scripts/release_frontend.py`.
- Infra is CloudFormation JSON/YAML in `infra/aws/`, and `infra/aws/*.md` holds
  the runbooks. Initial provisioning is manual. Don't run commands that change
  real AWS resources unless the user explicitly asks.
- Actions are pinned to commit SHAs and the token is read-only. Keep it that way.

## Conventions

- **Branches:** `main` is stable. Each sprint has an integration branch
  `sprint/N`. Feature and fix branches come off it, named like
  `sprint-1/feat/short-name` or `sprint-1/fix/short-name` (lowercase, hyphens).
  PRs target the sprint branch.
- **Commit subjects:** `feat(scope): details`, `fix: details`, `chore: details`.
- **Commit bodies:** use Markdown sections **Why / What / How / Files Changed**
  (a table) **/ Validation**. Validation lists only checks that actually ran and
  their real results, including anything skipped. Write multi-line messages to a
  file and commit with `git commit -F`.
- Commit, push, open PRs, merge or deploy only when asked.
- **Secrets:** never print, commit or copy the values in `.env`, `backend/.env`,
  `frontend/.env.local` or `.env.demo-accounts.json`. `.memory/` is ignored local
  assistant memory; keep it out of Git. The only certificate that belongs in Git
  is the public RDS CA bundle in `backend/certs/`.
- The user's shell is often PowerShell on macOS. When giving them commands that
  set environment variables, use `$env:NAME = "value"` rather than `export`.
- Each environment (Docker, native Postgres, AWS) has its own database. Ports:
  the native API runs on 8000 and the Docker API on 8001.
- When behavior changes, update the related docs too (`README.md`,
  `backend/README.md`, `frontend/README.md`, `backend/docs/*`, `infra/aws/*.md`).
