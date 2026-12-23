# CLAUDE.md

Rules for working in this repository. `README.md` is the user-facing overview.
**`docs/brain/` explains how each part works and why**: start at `docs/brain/Home.md` and
read only the notes your task touches. When behavior changes, update the matching note.

Threadnest is a members-only short-post app with two deployables:

- **`backend/`**: a FastAPI monolith (Python 3.12, SQLAlchemy 2, Alembic, PostgreSQL). It holds
  **all business rules and authorization**.
- **`frontend/`**: Next.js 16 App Router (React 19, TypeScript, Tailwind 4, shadcn/ui, SWR, zod).
  It handles presentation, plus a server-side gateway in `src/app/api/**` that holds the session.

No microservices, queues or Redis. Search is not built.

## Commands

From the repo root unless noted otherwise.

```sh
# Local stack: Postgres + migration job + API on 127.0.0.1:8001 + Mailpit on :8025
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

Python is linted with Ruff. The native API runs on 8000, the Docker API on 8001. Each
environment (Docker, native Postgres, the live site) has its own database.

## Backend rules (`backend/app`)

- **Visibility** (`docs/brain/Visibility rules.md`): every post read needs authentication. Filter
  what other members may see with `readable_by(viewer)`, never `Post.published` alone. Fetch one
  post with `visible_post()`: a post the viewer can't see is a **404, not a 403**. Only the author
  mutates a post (`require_author()`, 403). A private account's posts and lists go through
  `require_access()`.
- Pass `with_counts()` only posts the viewer may read: it issues signed photo links.
- Responses expose `author_username`/`author_picture_id`, never the email.
- Write routes depend on `limit_writes` instead of `get_current_user`.
- Validation errors never echo the input (the 422 handler in `main.py`). Keep it that way: it can
  hold a password or token.
- Give new text fields `pattern=NO_NUL` (`schemas.py`): PostgreSQL can't store NUL characters.
- Account deletion must also clear any new rate-limit key and stored file (`delete_account`).
- Never store or serve the original bytes of an uploaded image; both picture routes re-encode.
- `is_operator` is set only by `backend/scripts/set_operator.py`, never through the API.
- Reuse the helpers in `routers/posts.py` (`page_of`, `page_params`, `insert_once`, `notify`,
  `with_counts`), and `selectinload(Post.author)` to avoid N+1 queries.
- **Every model change needs a migration** in `backend/migrations/versions/`, named
  `NNNN_description.py` with `revision = "NNNN"` and a working `downgrade()`, on **both SQLite and
  Postgres**. Never give the app database role DDL rights.
- Tests are stdlib `unittest` classes that subclass `tests.base.ApiTestCase`, not pytest. Patch
  `os.environ` in tests of the deployment scripts, so they don't inherit GitHub runner context.

## Frontend rules (`frontend/src`)

- **Read `frontend/AGENTS.md` first**, and check `node_modules/next/dist/docs/` before using Next
  APIs: this version has breaking changes.
- The JWT lives only in the HttpOnly `threadnest_session` cookie. Never return it to client
  JavaScript or put it in localStorage.
- Every handler in `app/api/**` follows the steps in `docs/brain/Gateway.md`:
  `assertSameOrigin` (mutations), `requiredToken`, `readBody` with a strict zod schema or
  `readBytes`, `backend`/`backendResponse`, `json`, and `errorResponse(error, true)` in the `catch`.
  Validate path values with `postId()` or `username()`.
- Client code calls only same-origin `/api/*`, through `clientRequest` and SWR. Clear the SWR cache
  on sign-in and sign-out; add new list keys to `clearCache` in `lib/feeds.ts`.
- **UI:** signed-in screens and sign-in pages follow `docs/design/` ("The Reading Desk"). Look at
  `docs/design/screens/*.png` and read `docs/design/README.md` before building or restyling UI. It
  overrides the app sections of `DESIGN.md`. The landing page keeps its own design.
- Compose `components/ui/*` (shadcn-generated) rather than editing it.
- User-facing copy uses curly apostrophes (’) and short, friendly sentences.

## CI/CD and infrastructure

- `.github/workflows/ci.yml` runs four checks on PRs into `main`/`sprint/**` and pushes to them,
  and skips them on PRs when only `*.md` files or `docs/` changed.
- **Pushes to `main` publish the live site on Vercel** (with Neon and Vercel Blob): see
  `infra/vercel.md`. Run a new migration by hand before merging the code that needs it.
- `infra/aws/` and the AWS scripts are a record of the earlier setup. Don't run commands that
  change real AWS resources unless the user explicitly asks.
- Actions are pinned to commit SHAs and the token is read-only. Keep it that way.

## Conventions

- **Branches:** `main` is stable and each sprint has an integration branch `sprint/N`. Feature and
  fix branches come off it, named like `sprint-1/feat/short-name` or `sprint-1/fix/short-name`.
  PRs target the sprint branch.
- **Commit subjects:** `feat(scope): details`, `fix: details`, `chore: details`.
- **Commit bodies:** Markdown sections **Why / What / How / Files Changed** (a table)
  **/ Validation**. Validation lists only checks that actually ran and their real results,
  including anything skipped. Write multi-line messages to a file and commit with `git commit -F`.
- Commit, push, open PRs, merge or deploy only when asked.
- **Secrets:** never print, commit or copy the values in `.env`, `backend/.env`,
  `frontend/.env.local` or `.env.demo-accounts.json`. Keep `.memory/` out of Git, and
  every certificate and key. This repository is public, so nothing private goes in `docs/brain/` either.
- The user's shell is often PowerShell on macOS. When giving them commands that set environment
  variables, use `$env:NAME = "value"` rather than `export`.
- When behavior changes, update the related docs too (`README.md`, `backend/README.md`,
  `frontend/README.md`, `backend/docs/*`, `infra/vercel.md`).
