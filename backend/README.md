# Threadnest API

A social network backend for short posts and conversations, built with FastAPI
and PostgreSQL as a backend learning project.

## Architecture

This is a monolith: one FastAPI application deployed as a unit, using a shared
PostgreSQL database. Routers organize code inside the application; they are not
independently deployed microservices.

Registration (`POST /users`), login (`POST /login`), and current-user lookup
(`GET /users/me`) appear together under **Access Control** in the API docs.
Access control will also cover post ownership when that feature is added.

## Project structure

```text
backend/
├── app/
│   ├── main.py          # Application setup and current post endpoints
│   ├── database.py      # Database engine and session dependency
│   ├── models.py        # User and Post database models
│   ├── schemas.py       # Request and response validation
│   ├── security.py      # Password hashing and JWT helpers
│   ├── dependencies.py  # Authenticated-user dependency
│   └── routers/
│       ├── auth.py      # Login
│       └── users.py     # Registration and current-user lookup
├── tests/               # Isolated registration and authentication tests
├── docs/                # Feature designs and implementation plans
├── .env.example         # Configuration template, without real credentials
├── requirements.txt
└── requirements-dev.txt
```

The next structural improvement is to move post endpoints out of `main.py` into
`app/routers/posts.py`. Shared models and schemas are small enough to keep in
their current files for now. Database migrations should replace startup table
creation before changes such as adding post ownership to existing data.

## Run locally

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
Then generate your signing key and start the API in the same terminal:

```sh
export JWT_SECRET_KEY="$(venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
venv/bin/python -m uvicorn app.main:app --reload
```

Using PowerShell on macOS, the equivalent commands are:

```powershell
& ./venv/bin/python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit DATABASE_URL in .env before starting the API.
$env:JWT_SECRET_KEY = (& ./venv/bin/python -c "import secrets; print(secrets.token_hex(32))")
& ./venv/bin/python -m uvicorn app.main:app --reload
```

Copy the example only for initial setup; keep an existing `.env`. On Windows,
use `venv/Scripts/python.exe` instead of `venv/bin/python`.

PostgreSQL must be running with the connection settings in `.env` or the
`DATABASE_URL` environment variable. Environment variables take precedence.
The app loads `.env` from the `backend/` directory automatically; real `.env` files
are ignored by Git.
Application startup creates missing tables without resetting existing data.
Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

The signing key must be randomly generated and at least 32 bytes. Generate it
once per environment and retain it securely across restarts; changing it
invalidates existing tokens. The export above sets it for the current shell.
Alternatively, store the generated value in the ignored `.env` file as
`JWT_SECRET_KEY=your-generated-value` to retain it across terminal sessions.
The API refuses to start without a valid `JWT_SECRET_KEY`; no real key is committed.

## Register an account

Send `POST /users` with a JSON body:

```json
{
  "username": "alice_123",
  "email": "alice@example.com",
  "password": "a-long-example-password"
}
```

Success returns HTTP 201 with `id`, `username`, `email`, and `created_at`.
Passwords are stored as Argon2id hashes and never returned. Usernames and emails
are stored lowercase and must each be unique. A duplicate returns a generic
HTTP 409; invalid input returns HTTP 422 without echoing the submitted values.

Usernames allow 3–30 ASCII letters, digits, or underscores. Passwords allow
12–128 characters, must contain a non-whitespace character, and preserve spaces.

Hashing uses `pwdlib` with Argon2, following the
[FastAPI password-hashing guide](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/#install-pwdlib).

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
Deleted accounts cannot use existing tokens. Other invalid tokens return
HTTP 401 with a Bearer authentication challenge.

Refresh tokens, logout/revocation, email verification, recovery, rate limits,
and post ownership are not implemented yet. Tokens expire after 30 minutes;
log in again to obtain a new token. Existing post writes remain public.

## Tests

```sh
venv/bin/python -m unittest discover -s tests -v
```

Tests use a fresh in-memory SQLite database per test and do not modify the local
PostgreSQL database. A separate test-only signing key is supplied automatically.
PostgreSQL-specific behavior still needs integration testing.
