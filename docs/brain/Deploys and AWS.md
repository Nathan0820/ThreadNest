---
tags: [threadnest, infra, workflow]
---
# Deploys and AWS

| Part | Where |
| --- | --- |
| API, database, HTTPS | One `t4g.small` server in Singapore running ECS: the API, PostgreSQL 18 and Caddy. See `infra/aws/one-server.md` |
| Web | Amplify, Tokyo |

## Branches
Feature branches merge into `sprint/N` by PR. When a sprint closes, `sprint/N` merges into `main`.

**One sprint branch deploys when code is pushed to it.** It is named in `.github/workflows/ci.yml` and changes only at sprint close, so work in progress on the next sprint doesn't deploy. The steps to move it are in `infra/aws/continuous-deployment.md`.

A change to only `*.md` files or `docs/` skips the checks and the release (`scripts/release_needed.py`), so the live revision can be older than the branch.

## A release
Four checks, then the exact tested image is published, migrations run, ECS updates, readiness is checked, and the tested web bundle goes to Amplify. Identity is GitHub OIDC with no static keys. Code: `scripts/release_aws.py`, `scripts/release_frontend.py`.

Migrations are never downgraded automatically. Prefer a forward fix.

## Limits to know
- The API's only AWS access is `ApiTaskRole` in `infra/aws/server.yaml`: get, put and delete under `posts/` in the photo bucket, and sending email from one address. Its policies must match `api_policies()` in `scripts/release_aws.py`, or the release refuses to run. Database jobs have no task role. See [[Photos]].
- The bucket and role are live since 22 December 2026. The account's USD 25 budget alert was made outside the templates, so `infra/aws/budget.yaml` is not deployed.
- A release stops the old API before it starts the new one. A bad version is rolled back by ECS, which took about eight minutes in the rehearsal, and the API can be down for that long.
- Running it costs roughly USD 25 a month before credits.
- `scripts/deploy_aws.py` sets up the server and restores backups; its stack stages only preview without `--apply`.
- The server's database is dumped nightly to S3 and kept 14 days. CI restores a dump on every PR. The log lines `disk …` and `backup uploaded …` feed the alarms, so don't reword them.
- On the server, a task with a startup role (`…ExecutionRole`) writes its logs with that role, not the server's. Without `logs:` permission its logs vanish, and the backup and disk alarms get no data. `server.guard` checks this.

> [!warning] Don't change real AWS resources or GitHub settings without asking.

Runbooks: `infra/aws/README.md`, `infra/aws/operations.md`. Related: [[Testing]], [[Data model]].
