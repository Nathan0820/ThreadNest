# Sprint 1 release audit

On 19 December 2026, all six jobs in [GitHub Actions run 17](https://github.com/Nathan0820/ThreadNest/actions/runs/50430696721)
passed. The [Amplify preview](https://preview-ocfh--threadnest.amplify.app)
reported the same revision as the release, `6cfac79e4a59f9217c17bf16287cee7e3467fe76`.
The live tests covered the Sprint 1 demo. The Amplify production environment
was outside the scope of this release.

## How a change reaches the demo

```mermaid
flowchart TD
    Push[Push or merge into sprint/1] --> CI[Parallel GitHub Actions jobs]
    CI --> API[Backend tests and PostgreSQL migrations]
    CI --> Docker[Docker build and Compose tests]
    CI --> Infra[CloudFormation validation]
    CI --> Web[Next.js build and Chromium tests]
    API --> Gate{All passed and commit still current?}
    Docker --> Gate
    Infra --> Gate
    Web --> Gate
    Gate -->|No| Stop[Skip release]
    Gate -->|Yes| Image[Publish tested image to ECR]
    Image --> Migration[Run ECS migration task in Singapore]
    Migration -->|Exit code 0| Service[CloudFormation updates ECS Express service]
    Service --> Verify[Verify running task and HTTPS readiness]
    Verify -->|Passed and commit still current| Hosting[Deploy tested Next.js artifact to Amplify preview in Tokyo]
    Hosting --> Smoke[Verify revision, API readiness and origin checks]
    Migration --> DB[(Private RDS PostgreSQL)]
    Service --> DB
```

The [workflow](../../.github/workflows/ci.yml) also validates pull requests to
`main` and `sprint/**`, pushes to other matching branches, and manual runs.
Only pushes to `sprint/1` can deploy. Each deployment job uses GitHub OIDC
for temporary AWS credentials. Both jobs reuse artifacts from the same run.
The migration and API tasks use the same image digest.

The previous release checked ECS once after CloudFormation completed. The
primary deployment record updated about 26 seconds after that check failed.
The [release helper](../../scripts/release_aws.py) now makes up to 13 checks
10 seconds apart. It requires one primary deployment, the expected task
definition, a completed rollout and at least one running task. A failed rollout
of the expected task stops verification immediately.

## Browser and API results

Chromium ran against the public preview at 1440 and 390 CSS pixels wide.
The mobile checks used a narrow viewport on a desktop browser.

| Check | Observed result |
| --- | --- |
| Gateway and feed | Health and public feed returned HTTP 200. Health reported the deployed commit. |
| Navigation | Home, login and registration fit both widths. Signed-out visits to drafts and account redirected to login. |
| Accounts | Two registrations succeeded. The desktop user signed out and back in. The mobile account page fit the viewport. |
| Sessions | Both session cookies had Secure, HttpOnly and SameSite=Lax. After logout, both private post requests returned 401. |
| Private draft | The author reopened the saved draft after navigation. The second account received 404 for the draft. |
| Edit and publish | The author edited and published the draft. The second account saw it in the mobile feed without owner controls. |
| Ownership | Update and delete requests from the second account both returned 403. |
| Cleanup | The author deleted the post through the UI and received 204. A subsequent read returned 404. |

Two synthetic accounts remained after the audit. The audited release had no
account deletion route. Both browser sessions were
signed out. The six [local Playwright tests](../../frontend/tests/threadnest.spec.ts)
also passed against an isolated SQLite database.

## Persistence and next release

The [Docker job](https://github.com/Nathan0820/ThreadNest/actions/runs/50430696721/job/155603155264)
verified that accounts and posts survived removing and recreating containers.
CloudFormation showed the existing RDS instance was created before the release.
Neither observation proves that a specific live post survived an AWS rollout.

At the next planned release, use a controlled account to save a private draft
before deployment. Record its ID, verify the new release SHA through
`/api/health`, then sign back in and confirm the same draft ID, contents and
ownership before deleting it. This avoids publishing test content in the feed.

See the [backend runbook](continuous-deployment.md) and
[frontend runbook](frontend-deployment.md) for failure handling and rollback.
