# Threadnest

A social network for short posts and conversations. This repository contains
separate backend and frontend directories.

```text
threadnest/
├── backend/             # FastAPI application, tests, docs, and Python dependencies
│   ├── app/
│   ├── tests/
│   ├── docs/
│   ├── .env.example
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/            # Next.js, TypeScript, Tailwind CSS, shadcn/ui
├── compose.yaml         # API, database, and migrations
├── scripts/             # Docker environment setup and smoke checks
├── .env.example         # Docker configuration template
├── .gitignore
└── README.md
```

The backend is a monolith using PostgreSQL, with registration, login, current-user
lookup, and post CRUD protected by author ownership. Adding a frontend does not turn it into microservices.

## Run with Docker

From the repository root in PowerShell on macOS:

```powershell
& ./backend/venv/bin/python ./scripts/setup_docker_env.py
docker compose up --build --detach --wait
```

The setup script only uses Python's standard library; `python3 scripts/setup_docker_env.py`
works without a virtual environment too. It creates an ignored root `.env` with
random credentials and preserves an existing file.

Open **http://127.0.0.1:8001/docs**. Docker uses a separate, initially empty database;
register a new account there. Your native backend and database remain unchanged.
Migrations run before the API starts. The frontend is not containerized yet.

Stop the containers with `docker compose down`; database records remain in the
named volume. See the [Docker development guide](backend/docs/docker.md) for
configuration, logs, updates, and isolated smoke tests.

## Backend

See the [backend setup and API guide](backend/README.md) for installation,
environment configuration, PowerShell commands, and endpoint examples. Run its
commands from `backend/`; local settings and the virtual environment live there.
The PostgreSQL database remains named `threadnest`.

To run the backend tests from the repository root:

```sh
backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
```

On PowerShell for macOS, prefix the command with `& ./`. On Windows, use
`backend/venv/Scripts/python.exe` for the interpreter.

## Continuous integration

[GitHub Actions CI](backend/docs/ci.md) runs backend/PostgreSQL tests, Docker
integration checks, AWS infrastructure validation, and frontend lint, types,
production build, and browser tests on PRs into `sprint/1` or `main`, and on pushes
to integration branches. Open the PR Checks tab to view results. No repository
secrets are needed.

## AWS deployment

See the [AWS demo deployment guide](infra/aws/README.md) for Singapore ECS/Fargate,
private RDS, migration jobs, validation, costs, and cleanup.

## Frontend

The [Next.js frontend](frontend/README.md) includes a responsive monochrome feed,
registration and login, post editing, private drafts, and your account.

With the updated Docker backend running on port 8001, start the frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:3000**. See the frontend guide for configuration and tests.
