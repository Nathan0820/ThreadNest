# Continuous integration

Workflow: `.github/workflows/ci.yml`, displayed as **CI** in GitHub Actions.

## When checks run

- A pull request is opened, updated, or reopened with base `main` or `sprint/**`
  (including `sprint/10`). GitHub tests the proposed merge result by default.
- Changes are pushed to `main` or `sprint/**`, including merges into sprint branches.
- Manual dispatch is declared. The Run workflow button becomes available once
  this workflow exists on the repository's default branch (`main`).

Pushing an unmerged feature branch alone does not trigger CI; open a PR targeting
`sprint/10` to run the checks. This avoids running the same expensive Docker check
on both a feature push and its PR event. New runs cancel outdated runs for the
same PR or ref, except `sprint/10` push runs finish serially to avoid interrupting
migrations or deployment.

A first job, **Look for code changes**, runs `scripts/release_needed.py`. If only `*.md`
files or `docs/` changed, the four checks below are skipped, which GitHub counts as
passed. This applies to PRs and `sprint/10` pushes; pushes to other branches always run them.
If that job fails or can't tell, they run. **Re-run all jobs** always runs them.
Don't use a path filter on the workflow instead: the required checks would wait forever.

## Checks

| Job / check name | What it verifies |
|---|---|
| Backend tests and PostgreSQL migrations | Python 3.12 dependency installation, all unit/API tests, opt-in PostgreSQL migration tests, fresh migration, and schema drift |
| Docker build and Compose integration | Backend image build, registration/login, ownership, private drafts, persistent data, non-root runtime, and migration-failure startup gating |
| AWS infrastructure validation | CloudFormation schemas and infrastructure security rules |
| Frontend checks and browser integration | Node.js 24 dependency installation, ESLint, production build, TypeScript, and Chromium tests against a migrated disposable SQLite backend |

Jobs run in parallel on disposable Ubuntu 24.04 GitHub-hosted runners. The backend
job uses a healthy PostgreSQL 18 service with CI-only credentials. It sets
`TEST_POSTGRES_MIGRATIONS=1`, so PostgreSQL tests run rather than being skipped.
The job also migrates the fresh CI database to head and checks it against models.

The Docker job runs on an ARM runner, because the planned server is ARM. It builds and loads `threadnest-backend:dev` into the runner's Docker
engine; the Compose smoke script consumes that image without rebuilding it.
Build layers use the GitHub Actions cache, and pip uses the dependency-file cache.
The first run is expected to take longer than later cached runs. Jobs time out
after 15 minutes (backend) and 20 minutes (Docker and frontend).

The frontend job uses the npm lockfile cache, installs Chromium and its Linux
dependencies, and tests desktop and mobile flows against a separate local API.
Its database and JWT signing key are generated for that run; no AWS service is used.

The four validation jobs need no repository secrets, production database, native
`.env`, Docker registry login, or image publishing. Backend CD uses temporary
OIDC credentials and the configured deployment environment. Static database credentials in the workflow are
for the disposable CI service only. Docker smoke credentials are generated per
run and do not enter the image. The workflow uses `pull_request`, not privileged
`pull_request_target`; checkout does not persist its token. Action revisions are
SHA-pinned, and the workflow token has only `contents: read` permission. The deployment
jobs add `id-token: write` for OIDC, and the first job `actions: read` to find the last release.

The scripts clean up uniquely named test schemas/projects and print bounded
service logs on unexpected Docker failure before removing test resources.
GitHub-hosted runners are discarded after jobs, including cancelled runs.

## Backend deployment after CI

A fifth job, **Deploy sprint 10 backend**, depends on all four validation jobs and
runs only for pushes to `sprint/10`. It downloads the exact smoke-tested Docker
image, authenticates with AWS through OIDC, publishes by digest, runs migrations,
updates the existing service, and verifies readiness. The job times out after
45 minutes. Pull requests and manual CI dispatch never deploy, and neither does a push that
changes only documents.

This job becomes active after the workflow changes are merged into `sprint/10`.
Its `threadnest` environment must restrict deployment to that branch; the
non-secret role/account variables are configured during administrative setup.
See the [CD guide](../../infra/aws/continuous-deployment.md) for setup, first-run
verification, and rollback. The four validation checks remain appropriate for
PR branch rules; do not require the deployment job on PRs where it is skipped.

A sixth job, **Deploy sprint 10 frontend**, follows a successful backend release.
It promotes the tested Amplify artifact to Tokyo, configures the canonical HTTPS
origin, and verifies the frontend revision, API readiness, and registration origin
checks. The frontend validation job builds the adapter output; only a sprint push
packages and uploads it. See the [frontend hosting guide](../../infra/aws/frontend-deployment.md).

## Read results

After pushing the CI branch, open its PR into `sprint/10`. Open the PR's Checks tab
or the repository's Actions tab, then select **CI** and the failing job/step.
Python test output includes migration regression names. Docker output includes
smoke-check progress and recent service logs on unexpected failure.

A green local test run is not proof of a GitHub-hosted workflow run. Confirm the
actual PR checks are green before merging. The first hosted run is only available
after this branch is pushed and a matching event occurs.

CI does not automatically enforce a merge restriction. To enforce the checks,
configure a GitHub branch rule/ruleset for `main` and `sprint/*` requiring the four
check names above. Repository settings are not changed by this workflow.

## Reproduce locally

From the repository root, with backend dependencies installed and a PostgreSQL
server configured in `backend/.env`, run in PowerShell:

```powershell
$env:TEST_POSTGRES_MIGRATIONS = "1"
& ./backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
Remove-Item Env:TEST_POSTGRES_MIGRATIONS
```

PostgreSQL integration tests use disposable schemas. Do not run the workflow's
fresh-database migration step against an unrelated database; use a fresh disposable
database or schema. Local image/Compose checks are:

```powershell
& ./backend/venv/bin/python ./scripts/setup_docker_env.py
docker compose config --quiet
docker compose build
& ./backend/venv/bin/python ./scripts/smoke_docker.py
```

When actionlint is installed, validate workflow syntax with:

```powershell
actionlint .github/workflows/ci.yml
```

Update pinned action SHAs only after verifying the corresponding upstream release.
References: [GitHub PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers),
[setup-python](https://github.com/actions/setup-python), and
[Docker build-push-action](https://github.com/docker/build-push-action).
