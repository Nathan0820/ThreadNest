# Frontend hosting and continuous deployment

The Next.js frontend is configured for Amplify Gen 3 in **Tokyo
(`ap-northeast-1`)**. The FastAPI service and PostgreSQL database stay in Singapore.
The selected frontend environment is `preview`, representing the Sprint 1 demo;
the reserved `production` environment is not deployed by this workflow.

The hosting app and scoped execution roles have been provisioned. A website is
published by the first successful frontend deployment after the workflow changes
are merged into `sprint/1`. The public URL comes from Amplify's deployment metadata
and is written to the GitHub run summary; it is not guessed from an app name.

## Why this hosting arrangement

Amplify Gen 3 supports the project's Next.js version and provides HTTPS without a
custom domain. Singapore is not a supported Gen 3 hosting region; Tokyo is the
selected frontend region. Server-rendered requests and server-side API forwarding
cross regions, while static assets are served through Amplify's delivery layer.

The frontend uses the existing FastAPI authentication and PostgreSQL database. It
does not create Amplify authentication, an Amplify database, a new ECS service,
or another load balancer.

## Release ordering

```mermaid
flowchart LR
    CI[All four CI checks] --> Backend[Release API and run migrations]
    Backend --> Frontend[Publish tested Next.js bundle]
    Frontend --> Verify[Verify commit, API readiness, and origin checks]
```

The `frontend` validation job builds with the pinned Amplify Next.js adapter,
checks types, and runs the browser suite. On a `sprint/1` push, it packages the
`.amplify` output as a zip with the tested commit and Linux/amd64 identity, then
retains it as a one-day workflow artifact.

**Deploy sprint 1 frontend** runs only after **Deploy sprint 1 backend** succeeds
and confirms that it released the commit. Before obtaining temporary AWS
credentials, the frontend job checks that the commit is still the `sprint/1`
head. PRs, other branches, manual CI dispatch, failed backend releases, and stale
commits do not deploy the website.

The frontend job uploads the prebuilt artifact and requests a
`PREBUILT_ARTIFACT` deployment. Amplify does not rebuild the source or reinstall
dependencies during this promotion. Packaging rejects another revision, native
non-Linux builds, external/symbolic links, unsafe archive paths, `.env` files,
and app- or environment-level Amplify backend configuration.

The release helper waits for deployment success and checks:

- The deployed environment has the expected origin and commit variables.
- `/api/health` reports that exact commit and reaches the deployed API's readiness endpoint.
- An empty registration request from the real website origin reaches form
  validation (422), while a foreign origin is rejected (403). These checks do not
  create accounts or posts.

Use the **Website** link in the GitHub run summary, rather than a deployment's
unique snapshot URL. Open the site, register/sign in, publish a post, and verify
draft privacy with another account to confirm the full user flow after the first
hosted release.

## Runtime configuration

These are server-side Amplify environment variables, not committed values:

| Variable | Value/source |
| --- | --- |
| `API_BASE_URL` | Existing service stack's HTTPS endpoint in Singapore |
| `APP_ORIGIN` | Actual stable Amplify environment URL |
| `NODE_ENV` | `production` |
| `RELEASE_REVISION` | Exact tested Git commit |

The frontend gateway continues to keep the backend JWT in an HttpOnly,
SameSite=Lax cookie, Secure in production. Neither the JWT key nor database
credentials are copied to Amplify. Browser traffic stays on the frontend origin;
server-side requests reach the API over HTTPS.

Before the first successful deployment, Amplify may not have allocated the stable
alias URL. In that case the helper deploys the tested artifact, reads the actual
URL, sets `APP_ORIGIN`, and redeploys the **same artifact** before declaring the
release healthy. Subsequent releases already know the stable origin and need one
deployment. The initial deployment is not reported as ready before origin checks
pass; deployment failure or timeout stops the workflow.

## Permissions and configuration

The existing GitHub OIDC role remains restricted to the `sprint-1-demo` GitHub
environment, which allows only `sprint/1`. Frontend additions grant reads of this
Amplify app, preview deployment/variable operations, and artifact upload. They do
not grant deployment to Amplify `production`, app deletion, execution-role changes,
or creation of Amplify authentication/database resources. Artifact source upload
uses a wildcard resource because that API is not scoped to an app.

Amplify assumes separate frontend `preview` and `production` execution roles,
restricted by source account and exact environment ARN. Each has only a
CloudWatch log-writing policy for this app, no broad managed policy, and runs in
`SCOPED` mode. The app does not need AWS data-service access: it talks to FastAPI.
The setup uses the API's explicit environment-role configuration rather than
creating the CLI's default PowerUserAccess execution roles.

From the repository root, validate a fresh setup before applying it:

```powershell
& ./backend/venv/bin/python -m pip install -r scripts/requirements-deployment.txt
& ./backend/venv/bin/python scripts/configure_frontend.py --account-id YOUR_ACCOUNT_ID
```

The default operation renders policies into ignored `.memory/frontend/` and
validates them with IAM Access Analyzer without creating resources. After review:

```powershell
& ./backend/venv/bin/python scripts/configure_frontend.py --account-id YOUR_ACCOUNT_ID --apply
& ./backend/venv/bin/python scripts/configure_cd.py --account-id YOUR_ACCOUNT_ID --apply
```

The first helper configures the frontend-only app, log-only roles, server
variables, and non-secret GitHub environment variables (`AWS_FRONTEND_REGION`,
`AMPLIFY_APP_NAME`, and `AMPLIFY_ENVIRONMENT`). The second validates and applies the
combined backend/frontend OIDC deployment policy. Read back the app, environment,
role policies, and GitHub branch rule when repairing configuration. Existing apps
not tagged as owned by this setup, or apps with an Amplify backend, are refused.
Do not connect native Git deployment triggers: those would run independently of
the existing CI/backend gate.

The frontend execution permissions and both execution trust policies validated
with no findings. The expanded CI permissions policy also validated with no
findings. The existing OIDC trust advisories and branch enforcement remain
explained in the [CD guide](continuous-deployment.md).

## Local build and validation

From `frontend/`:

```powershell
npm ci
npm run lint
npm run build:hosting
npm run typecheck
npm run test:e2e
```

Stop an existing Next.js development server before running the browser suite.
The adapter command runs the existing Next.js production build, validates the
compute bundle, and writes `.amplify/`. That directory is generated output and is
ignored by Git, ESLint, and TypeScript. Normal local development still uses
`npm run dev` and the Docker API on port 8001.

The deployable archive is packaged on the Linux GitHub runner because native
runtime dependencies must match hosting. A macOS build is useful to verify the
adapter output but is intentionally rejected by the release packager.

Backend release tests also cover frontend artifact identity, exclusion of
private/unsafe files, platform guards, account checks, failed deployment handling,
and first-release origin setup:

```powershell
& ./backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
```

## Failure and recovery

If backend deployment fails, frontend deployment is skipped. If frontend deployment
fails, the already successful backend release remains; do not automatically
roll back database migrations to compensate. Keep API changes compatible with the
previous web app while releasing the new one.

For a failed or timed-out Amplify deployment, inspect that deployment ID before
retrying. A timeout does not prove that deployment stopped. The helper records
and reports the ID rather than silently issuing another deployment. Runtime logs
are available through `aws amplifygen3 logs get --app threadnest --env preview
--region ap-northeast-1` with authorized credentials.

Amplify retains deployment snapshots. An explicit web rollback does not roll back
the API or database. Follow Amplify's environment rollback procedure and verify
that the previous frontend remains compatible with the running backend. IAM and
app cleanup are separate from routine release and require deliberate operator
action; the existing [AWS cleanup guide](README.md#rollback-and-cleanup) covers the
backend resources.

References: [Next.js support](https://docs.aws.amazon.com/amplify/latest/userguide/ssr-supported-features.html),
[prebuilt deployment from GitHub Actions](https://docs.aws.amazon.com/amplify/latest/userguide/build-with-amplifygen3-github-actions.html),
[execution role scoping](https://docs.aws.amazon.com/amplify/latest/userguide/add-IAM-roles.html).
