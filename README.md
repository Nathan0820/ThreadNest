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
├── frontend/            # Reserved for the frontend application
├── .gitignore
└── README.md
```

The backend is a monolith using PostgreSQL, with registration, login, current-user
lookup, and post CRUD protected by author ownership. Adding a frontend does not turn it into microservices.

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

## Frontend

The [frontend directory](frontend/README.md) is ready for the future UI. No frontend
framework has been selected or installed yet.
