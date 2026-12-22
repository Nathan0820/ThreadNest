---
tags: [threadnest, infra, workflow]
---
# Deploys and AWS

| Part | Where |
| --- | --- |
| API | ECS Fargate, Singapore: one small task |
| Database | Private single-AZ RDS PostgreSQL |
| Web | Amplify, Tokyo |

## Branches
Feature branches merge into `sprint/N` by PR. When a sprint closes, `sprint/N` merges into `main`.

**One sprint branch deploys on every push.** It is named in `.github/workflows/ci.yml` and changes only at sprint close, so work in progress on the next sprint doesn't deploy. The steps to move it are in `infra/aws/continuous-deployment.md`.

## A release
Four checks, then the exact tested image is published, migrations run, ECS updates, readiness is checked, and the tested web bundle goes to Amplify. Identity is GitHub OIDC with no static keys. Code: `scripts/release_aws.py`, `scripts/release_frontend.py`.

Migrations are never downgraded automatically. Prefer a forward fix.

## Limits to know
- The API task reaches only port 443 and the database, so SMTP can't work from it.
- The API's only AWS access is `ApiTaskRole` in `infra/aws/tasks.json`: get, put and delete under `posts/` in the photo bucket. Its policy must match `photo_policy()` in `scripts/release_aws.py`, or the release refuses to run. Database jobs have no task role. See [[Photos]].
- The bucket and role are live since 22 December 2026. The account's USD 25 budget alert was made outside the templates, so `infra/aws/budget.yaml` is not deployed.
- The deployment alarm counts 4xx. A scanner's burst of 404s once rolled back a healthy release; rerunning the failed jobs fixed it.
- Running it costs roughly USD 60 to 80 a month before credits. Sprint 10 replaces most of it with one server; the templates exist but aren't applied. See `infra/aws/one-server.md`.
- On `sprint/10`, the release scripts, deploy role and `monitoring.yaml` already target that server, so they don't work with the live setup. Live releases still use the `sprint/9` versions. `photo_policy()` there must match `ApiTaskRole` in `infra/aws/server.yaml`.
- The move follows `infra/aws/move.md`. `scripts/deploy_aws.py` sets up the server, copies and restores; its stack stages only preview without `--apply`. A restore of a copy keeps the API off unless every table's row count and checksum match.
- The server's database is dumped nightly to S3 and kept 14 days. CI restores a dump on every PR. The log lines `disk …` and `backup uploaded …` feed the alarms, so don't reword them.
- On the server, a task with a startup role (`…ExecutionRole`) writes its logs with that role, not the server's. Without `logs:` permission its logs vanish, and the backup and disk alarms get no data. `server.guard` checks this.

> [!warning] Don't change real AWS resources or GitHub settings without asking.

Runbooks: `infra/aws/README.md`, `infra/aws/operations.md`. Related: [[Testing]], [[Data model]].
