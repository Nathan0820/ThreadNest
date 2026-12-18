# Docker development guide

Run Docker commands from the repository root (`threadnest/`). Docker Desktop must
be running and provide Compose v2. The Python setup helper requires only the
standard library and works with the existing backend virtual environment.

## Start

PowerShell on macOS:

```powershell
& ./backend/venv/bin/python ./scripts/setup_docker_env.py
docker compose config --quiet
docker compose up --build --detach --wait
```

For bash/zsh, omit `& ./` before the Python command. Without the existing virtual
environment, run `python3 scripts/setup_docker_env.py` (or `python` on Windows).
On Windows, the virtual-environment interpreter is `backend/venv/Scripts/python.exe`.

The first build downloads Python and PostgreSQL images and compiles the PostgreSQL
Python driver. After startup, open http://127.0.0.1:8001/docs. Register an account
using POST /users, log in through POST /login, and authorize with the returned token.
The container database starts empty; native accounts are not copied automatically.

## Services

| Service | Purpose |
|---|---|
| `db` | PostgreSQL 18, private to the Compose network, with a readiness check |
| `migrate` | Runs `alembic upgrade head` after PostgreSQL becomes healthy, then exits |
| `backend` | Non-root API process, started only after migration success |

A successful `migrate` container is expected to show `Exited (0)`. The API's HTTP
health check verifies it responds; it is not a continuous database-readiness check.
Dependencies follow Docker's [Compose startup-order guidance](https://docs.docker.com/compose/how-tos/startup-order/).

The image builds dependencies in a separate stage, leaving compilers out of the
runtime. Its allowlisted build context excludes virtual environments, local
configuration, private keys, caches, tests, and documentation. No secrets are
embedded in the image. This setup is for local development; production deployment,
TLS, and frontend containers are separate work.

## Configuration

| File | Used by |
|---|---|
| Root `.env` | Docker Compose only |
| Root `.env.example` | Docker configuration template, safe to commit |
| `backend/.env` | Native backend only |

The initializer creates independent random `DOCKER_POSTGRES_PASSWORD` and
`DOCKER_JWT_SECRET_KEY` values, plus `DOCKER_API_PORT=8001`. It never replaces an
existing root `.env`. If you copy `.env.example` manually, fill both secrets before
running Compose; blank secrets are rejected. The API validates the JWT key is at
least 32 bytes. Do not use `docker compose config` without `--quiet` when sharing
output, because expanded configuration includes secrets.

Docker-prefixed names avoid conflicts with native `JWT_SECRET_KEY` and
`DATABASE_URL` exports. Exported `DOCKER_*` variables still override root `.env`.
Retain the Docker environment file across restarts: changing the JWT key invalidates
tokens, and changing only the password variable does not update an initialized
PostgreSQL account. Database passwords travel via `PGPASSWORD`, so URL-reserved
characters do not need to be encoded into a connection URL.

The host API binding is `127.0.0.1:${DOCKER_API_PORT}:8000`. Change `DOCKER_API_PORT`
in root `.env` if port 8001 is occupied. PostgreSQL has no host port mapping; its
service address is `db:5432`, which avoids your native PostgreSQL port.

## Update, inspect, and stop

After application or migration changes:

```powershell
docker compose up --build --detach --wait
```

Source is copied into the image rather than bind-mounted. Rebuild to apply code
changes. Startup runs outstanding migrations; restart alone does not rebuild code.

```powershell
docker compose ps --all
docker compose logs --tail 100 backend migrate
docker compose exec backend python -m alembic current
docker compose down
```

`down` preserves database records in `threadnest_postgres_data`. PostgreSQL 18 uses
a version-specific data directory, so the volume mounts at `/var/lib/postgresql`,
as documented by the [official PostgreSQL image](https://hub.docker.com/_/postgres).
Do not add `--volumes` to normal shutdown: it deletes this Docker database.
If migrations fail, inspect `migrate` logs, fix the cause, and rerun `up`; avoid
`--no-deps` when starting the API because that bypasses migration gating.

## Isolated smoke test

Build first, then run:

```powershell
docker compose build
& ./backend/venv/bin/python ./scripts/smoke_docker.py
```

The smoke script creates a uniquely named Compose project and private temporary
configuration. It verifies migrations, registration/login, current-user lookup,
post ownership, draft privacy, non-root execution, and persistence after containers
are removed/recreated. It also confirms a deliberately failed migration prevents
API startup. It then removes only its own test containers, network, and database
volume. It never writes test accounts to the development Docker database or native
PostgreSQL. Docker downloads/images may remain cached for subsequent builds.
