# Threadnest

Threadnest is a full-stack social app for short posts and conversations, inspired
by Threads. It combines a responsive web interface with a FastAPI
backend, PostgreSQL persistence, and an AWS deployment defined in code.

Members can keep private drafts, publish posts, like them and join conversations.
The backend enforces ownership and visibility across feeds, shared links and private history.

## Current capabilities

- **Accounts:** register, sign in, sign out, view account details, and delete your account.
- **Profile pictures:** select the camera on Account to preview, replace or remove
  a public photo. The app accepts JPG, PNG and WebP files up to 5 MB and saves
  only a center-cropped 256 × 256 JPEG thumbnail. Initials appear by default.
- **Appearance:** the app follows the device’s light or dark setting until you
  flip the Dark mode switch in the desktop sidebar or the sun or moon button in
  the mobile header. Each browser then remembers that choice.
- **Members-only feed:** sign in to read published posts and open individual posts.
  A private account’s posts reach only the followers it approves.
- **Photos:** add up to four JPG, PNG or WebP photos to a post. Camera and location
  data are removed.
- **Post management:** create, edit, delete, and publish your own posts.
- **Interactions:** like or unlike published posts, add comments, and edit or delete
  your own comments. Post authors can close and reopen comments.
- **Private history:** open **Account → Likes and comments** to remove your
  interactions, even when the author has moved a post back to drafts.
- **Private drafts:** save unfinished posts, publish them later, or move a published
  post back to drafts. Other accounts cannot read your drafts.
- **Responsive interface:** desktop and mobile navigation, loading and empty
  states, recoverable errors, and confirmation before deleting or discarding work.
- **Backend operations:** explicit Alembic migrations, process/database health
  endpoints, Docker development, and automated sprint-branch releases to AWS.

Feeds load 20 posts at a time with **Load more**. Members can follow each
other, and Home's Following tab shows only the people you follow. Search,
profile bios and videos are still outside the current release.

## Architecture

```mermaid
flowchart LR
    Browser[Browser] -->|Same-origin requests| Web[Next.js web app and API gateway]
    Web -->|Bearer token for authenticated requests| API[FastAPI application]
    API -->|SQLAlchemy| DB[(PostgreSQL)]
    Client[Swagger or API client] -->|Direct API requests| API
```

The backend is a **monolith**: access control, posts, and health checks belong to
one FastAPI application and share one database. Routers organize responsibilities
inside that application. The Next.js web app is a separate presentation layer;
its `/api` handlers forward a defined set of operations to FastAPI.

This keeps business rules and authorization in the backend while letting the web
app manage browser sessions. There are no independently deployed business
microservices, message queues, or Redis services in the current implementation.

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Web interface | Next.js App Router, React, TypeScript | Pages, navigation, forms, and browser session gateway |
| UI | Tailwind CSS, shadcn/ui with Radix, self-hosted Manrope | Responsive styling and interactive components |
| API | FastAPI, Pydantic | Request validation, access control, and post operations |
| Persistence | PostgreSQL, SQLAlchemy, Alembic | Relational data, constraints, and versioned migrations |
| Local runtime | Docker Compose | API, PostgreSQL, and a migration job |
| Cloud backend | ECS on one EC2 server, PostgreSQL, Caddy, ECR, Secrets Manager, CloudWatch | Containers, database, HTTPS, secrets, and logs |
| Cloud frontend | Amplify Gen 3 in Tokyo | Next.js SSR hosting with HTTPS and tested-artifact releases |
| Infrastructure and CI | CloudFormation, GitHub Actions | Repeatable AWS configuration and automated validation |

### Authentication and data visibility

1. A registration or sign-in form calls the Next.js gateway on the same origin.
2. FastAPI hashes passwords with Argon2id and issues a signed, 30-minute JWT after
   successful authentication.
3. The gateway stores the JWT in an **HttpOnly, SameSite=Lax cookie**, marked
   Secure in production. It does not return the token to browser JavaScript or
   store it in localStorage.
4. For authenticated API requests, the gateway forwards the token to FastAPI.
   The backend validates the token, resolves the user, and enforces ownership.

Signed-out visitors see an interactive introduction and a local writing preview.
All post reads require authentication, including shared links and the latest post. Drafts are visible only to their author;
a request by another account receives 404. Only the author can edit or delete a
post. Post responses expose the author's username, not their email.

Browser mutation requests must have a matching Origin. Local checks use the
actual request host so both `localhost` and `127.0.0.1` work; production reverse
proxies use an explicit `APP_ORIGIN`. Session and gateway responses disable
caching, and client data is cleared on sign-in and sign-out.

Sign-out removes the browser cookie. It does **not** revoke an already copied API
token; that token remains valid until expiry. Refresh tokens, email verification
and password recovery are still future work. Sign-in, sign-up and writes are
rate limited; see the backend guide.

### Deleting an account

On the Account page, select **Delete account**, enter the current password and
confirm. The browser sends the displayed username and password to the same-origin
gateway. FastAPI checks the active session and credentials at `POST /users/me/delete`.
It removes the account, its posts and drafts, all interactions on those posts,
and the member’s likes and comments on other posts in one transaction. Other
accounts remain intact. Existing backups follow their normal retention schedule.

Deletion invalidates existing sessions. The first deployment of this change
also requires everyone to sign in again because older tokens lack the account
binding used to prevent access after a numeric user ID is reused.

## Run locally

### Prerequisites

- Git, Docker with Compose, Node.js 24, and npm.
- Python 3.12 for the setup script and backend tests.

The commands below work in PowerShell on macOS as well as zsh/bash. On Windows,
use your installed Python command and the Windows virtual-environment interpreter
path where needed.

### 1. Start the API and database

From the repository root:

```sh
python3 scripts/setup_docker_env.py
docker compose up --build --detach --wait
```

The setup script creates an ignored root `.env` with random local credentials
and preserves an existing file. Compose starts PostgreSQL, runs Alembic
migrations, then starts the API after migrations succeed. You do not need a
Python virtual environment just to run this setup script.

### 2. Start the frontend

In a second terminal, from the repository root:

```sh
cd frontend
npm ci
npm run dev
```

| Local address | Purpose |
| --- | --- |
| http://localhost:3000 | Web app |
| http://127.0.0.1:8001/docs | Docker API Swagger documentation |
| http://127.0.0.1:8001/health/live | API process health |
| http://127.0.0.1:8001/health/ready | Database connectivity check |
| http://127.0.0.1:8025 | Mailpit: verification and recovery emails sent by the Docker API |

Register an account in the web app, then create a post or save a draft. There are
no seeded accounts or posts. Docker, native PostgreSQL, and AWS use **separate
databases**; an account created in one is not automatically available in another.

You can also open the frontend at `http://127.0.0.1:3000`. Keep using the same
hostname during a session because cookies belong to that hostname.

### Configuration

| File or variable | Used by | Meaning |
| --- | --- | --- |
| Root `.env` | Docker Compose | Local database password, JWT key, and optional API port; generated by the setup script |
| `backend/.env` | Native Python API | Native database connection and JWT key; see the backend guide |
| `frontend/.env.local` | Next.js server | Optional frontend overrides; start from `frontend/.env.example` |
| `API_BASE_URL` | Next.js server | Backend origin; defaults to `http://127.0.0.1:8001` |
| `APP_ORIGIN` | Next.js server | Exact public HTTPS frontend origin behind a production reverse proxy; leave unset for normal local development |
| `GATEWAY_SECRET` | Next.js server and API | Optional shared secret of at least 32 characters. When both sides have it, the gateway forwards each browser’s address and the API limits sign-in and sign-up per address; without it only the per-email and per-account limits apply |
| `SES_FROM` | API | Sender address on AWS. When set, email goes through the Amazon SES API with the task’s role |
| `SMTP_HOST`, `SMTP_PORT`, `MAIL_FROM` | API | Local mail server without a sign-in, and its sender address. Compose points them at Mailpit. Without `SES_FROM` or `SMTP_HOST` no email is sent |
| `APP_ORIGIN` | API | The web origin used to build links in emails (default `http://localhost:3000`) |

The frontend works with the Docker defaults without creating `.env.local`. For a
native API on port 8000, set `API_BASE_URL=http://127.0.0.1:8000` in that file.
Restart Next.js after changing its environment settings. Keep credentials out of
Git and out of `NEXT_PUBLIC_*` variables.

See the [frontend guide](frontend/README.md), [native backend guide](backend/README.md),
and [Docker guide](backend/docs/docker.md) for alternative setups and diagnostics.

### Stop and restart

Stop the frontend with `Ctrl+C`. From the repository root, stop Compose with:

```sh
docker compose down
```

The database remains in its named volume. Run the startup commands again to
restart, including `--build` when backend source changes. Removing the database
volume deletes local records; normal shutdown does not require removing it.

## Verify the main flows

1. Register and sign in, then publish a post and confirm it appears on Home.
2. Save another post as a draft and confirm it appears under Drafts.
3. Use an incognito window with a second account. The published post should be
   visible; the first account's draft and editing controls should be unavailable.
4. Like the post from the second account and add a comment. Reload the post as
   the author and check for one like and one comment.
5. Edit the comment and unlike the post from the second account. Reload both
   windows and verify the edited text, one comment and zero likes.
6. Move the post to drafts as the author. From the second account, remove the
   comment in private history. Republish and check that the comment stays gone.
7. Delete the post and sign out. Confirm private pages require sign-in again.

For direct API testing, register through `POST /users`, sign in through
`POST /login`, and paste the returned token alone into Swagger's **Authorize**
field. The web app manages its own cookie; Swagger uses the bearer token.

## Automated validation

Install backend test dependencies once, from the repository root:

```sh
python3 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements-dev.txt
```

In PowerShell on macOS, prefix the second command with `& ./`. On Windows, use
`backend/venv/Scripts/python.exe` for that interpreter. Installing the PostgreSQL
driver may require local PostgreSQL client build tools.

Run backend tests:

```sh
backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
```

Default API/migration tests use isolated SQLite databases. PostgreSQL migration
integration is opt-in and uses disposable schemas; see the
[backend testing instructions](backend/README.md#tests).

From `frontend/`, run:

```sh
npm run lint
npm run build
npm run typecheck
npm run format:check
npx playwright install chromium
npm run test:e2e
```

Stop an existing `npm run dev` process before running browser tests. Playwright
starts its own Next.js server on port 3100 and a separate migrated FastAPI server
on port 8012. It generates a temporary database and JWT key and cleans up test
data afterward; it does not use your normal local database or AWS.

Coverage includes two-account draft privacy, ownership, registration/login,
publishing/deleting, session handling, rejected cross-site requests, both local
hostnames, request retries, and mobile navigation/unsaved changes. Restart your
normal frontend with `npm run dev` after testing.

## CI and deployment

GitHub Actions runs four jobs on pull requests into `main` or `sprint/**`, and on
pushes to those integration branches:

| Check | What it verifies |
| --- | --- |
| Backend tests and PostgreSQL migrations | API behavior, migration regressions, fresh migrations, and schema drift |
| Docker build and Compose integration | Container startup, API flows, persistence, migration failure handling, and cloud database-role isolation |
| AWS infrastructure validation | CloudFormation schemas and project-specific security rules |
| Frontend checks and browser integration | Lint, production build, TypeScript, and Chromium integration flows |

These checks use disposable resources on the runner and require no production
AWS credentials. See the [CI guide](backend/docs/ci.md) for exact triggers and
local reproduction commands. Pull requests and `sprint/10` pushes that
change only documents skip them.

**Backend and frontend CD target `sprint/10`.** Each push or PR merge into that
branch that changes more than documents runs all four checks, then promotes the exact tested
Docker image to ECR, runs migrations, updates the existing ECS service, and checks
HTTPS readiness. The frontend job then deploys the tested Next.js artifact to
Amplify in Tokyo and verifies its commit, API connection, and origin validation.
GitHub OIDC provides temporary AWS credentials. PR validation,
`main` pushes, document-only changes, and manual CI dispatch do not deploy. See the
[continuous deployment guide](infra/aws/continuous-deployment.md) for access setup,
release ordering, verification, and rollback.

The backend demo is in Singapore (`ap-southeast-1`) on [one server](infra/aws/one-server.md)
that runs the API, PostgreSQL and Caddy. Initial infrastructure provisioning remains manual. The
[preview](https://preview-ocfh--threadnest.amplify.app) runs on Amplify
in Tokyo (`ap-northeast-1`). See the [Sprint 1 release audit](infra/aws/sprint-1-audit.md)
for the CI/CD diagram, live browser results, and remaining verification work.
The [operations guide](infra/aws/operations.md) covers branch rules, monitoring,
and the AWS cost estimate.

The AWS setup uses separate bootstrap, migration, and application database
identities, immutable image digests, and health checks.
It is a demo configuration with everything on one server, rather
than a high-availability production deployment. See
[One server](infra/aws/one-server.md) for architecture, releases, backups and alarms.
The [AWS guide](infra/aws/README.md) covers the shared parts, secrets and photo costs.

## Repository layout

```text
threadnest/
├── backend/
│   ├── app/              # API routers, models, schemas, security, database
│   ├── migrations/       # Versioned Alembic schema changes
│   ├── tests/            # API, authorization, health, and migration coverage
│   ├── scripts/          # Database adoption, bootstrap, and migration tasks
│   └── docs/             # Docker, CI, and rollout guides
├── frontend/
│   ├── src/app/          # Pages and explicit server-side API gateway routes
│   ├── src/components/   # App screens and shadcn/ui components
│   ├── src/lib/          # Validation, types, and API/session helpers
│   ├── tests/            # Playwright integration scenarios
│   └── scripts/          # Isolated browser-test backend runner
├── infra/aws/            # CloudFormation templates and security rules
├── scripts/              # Docker setup, deployment, validation, smoke checks
├── .github/workflows/    # Continuous integration
└── compose.yaml          # Local database, migration, and API services
```

## Product planning

The [project brain](docs/brain/Home.md) is a set of short linked notes on how each part works and why
(open `docs/brain` as an Obsidian vault to browse the graph).

The [draft PRD](docs/product/PRD.md) proposes a small-group pilot centered on
members-only conversations and private drafts. The [sprint plan](docs/product/sprints.md)
covers paginated feeds, likes, comments, profiles and following through Sprint 4.
Upcoming milestones include activity, moderation, recovery and pilot feedback.
