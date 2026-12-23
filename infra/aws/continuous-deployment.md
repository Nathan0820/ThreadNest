# Continuous deployment

> **Record only.** The site moved to [Vercel](../vercel.md) on 23 December 2026.

Threadnest releases the existing AWS demo backend after a successful push to
`sprint/10`, including a feature PR merge. A frontend deployment job follows a
successful backend release. See the
[Tokyo frontend hosting guide](frontend-deployment.md).

## Release flow

```mermaid
flowchart LR
    Merge[Push or merge into sprint/10] --> Checks[Four CI checks]
    Checks --> Artifact[Exact tested Docker image]
    Artifact --> Identity[Temporary AWS credentials via OIDC]
    Identity --> ECR[Publish image and resolve digest]
    ECR --> Definitions[API and migration task revisions]
    Definitions --> Migration[Run migration task]
    Migration --> Service[Update existing service stack]
    Service --> Health[Verify HTTPS readiness]
```

1. Backend/PostgreSQL, Docker, infrastructure, and frontend checks must all pass.
2. The Docker job labels the image with the commit SHA, runs both smoke suites,
   and uploads that image as a one-day artifact. Failed smoke tests do not produce
   a release artifact.
3. The deployment job verifies that the commit is still the head of `sprint/10`.
   Superseded commits are skipped before obtaining AWS credentials.
4. The job downloads and loads the tested image. It checks Linux/arm64 and the
   revision label before publishing; it does not rebuild the image.
5. ECR receives a tag containing the commit, workflow run, and attempt. The helper
   resolves its immutable `@sha256:` URI for both migration and API task definitions.
6. The migration task must exit successfully before traffic is updated. Failure
   stops the release. An interrupted or timed-out migration is stopped; the helper
   never automatically downgrades the database.
7. CloudFormation updates only the server API stack's `ApiTaskArn`, reusing
   its template and other parameter values. The old API stops before the new one
   starts, so the site is down for a short time. See [One server](one-server.md#releases).
8. The workflow waits for stack completion, confirms the expected API task
   parameter and polls ECS every 10 seconds for up to 13 observations. The
   primary deployment can lag behind CloudFormation. It must report `COMPLETED`
   with the expected task definition and at least one running task before the
   workflow checks the public HTTPS `/health/ready` response.

The GitHub run summary records the commit, image digest, previous API task ARN,
new API and migration task ARNs, and the resulting endpoint. A green unit test
or policy simulation is not evidence that this hosted release succeeded: verify
the first `sprint/10` run and its readiness result after merging.

## Triggers and ordering

- Pull requests run validation only. They never receive the deployment role.
- Pushes to `main` and other sprint branches run validation without deploying.
- Only a **push to `refs/heads/sprint/10`** can enter the deployment job.
- A change to documents only (`*.md` files and `docs/`) skips the checks and
  the release. On a push, `scripts/release_needed.py` looks at every commit since the last
  finished release, so code left behind by a failed or skipped release is still checked and
  released. If it can't tell, everything runs. The live revision can therefore be older than the branch.
  To release anyway, choose **Re-run all jobs** on the branch's newest run.
  This also runs every check.
- Manual CI dispatch remains validation-only.
- In-flight `sprint/10` workflows are not cancelled by a newer push. This avoids
  interrupting migrations or CloudFormation updates; queued obsolete releases are
  skipped. GitHub can replace an older pending workflow with a newer one.
- Required CI checks should remain the four validation checks, not the deployment
  job, which is intentionally skipped on PRs.

The release helper also checks the GitHub repository, event, branch, and revision.
Infrastructure provisioning, master bootstrap, and database-role repair stay
operator-controlled in `scripts/deploy_aws.py`.

## Deployment identity

The GitHub environment is `threadnest`, with a custom branch rule allowing only
`sprint/10` and no deployment tags. The environment contains **non-secret**
variables for the AWS role/account and the frontend target region/app/environment. It stores no permanent AWS keys,
database passwords, or JWT secret.

The IAM role is `threadnest-demo-github-cd`. Its trust policy requires:

- GitHub's OIDC provider and the exact `sts.amazonaws.com` audience.
- This repository's exact OIDC subject prefix and the `threadnest` environment.

GitHub repositories can use immutable owner/repository IDs in their subject.
The setup helper queries the actual format rather than assuming a name-only
subject. AWS IAM has no general support for arbitrary GitHub token claims, so
branch restrictions are enforced by the GitHub environment plus workflow guards.
Do not remove the environment branch rule while retaining the environment trust.

### Moving releases to a new sprint branch

Keep the GitHub environment named `threadnest` across sprints. The IAM role
trusts this exact name. To change the release branch without changing the role,
follow these steps.

1. Change the branch in `ci.yml`, `scripts/release_aws.py`,
   `scripts/release_frontend.py`, `scripts/configure_cd.py` and
   `backend/tests/test_frontend_cd.py`. Update every doc that names the release
   branch or sprint (`git grep -niE 'sprint[/ -]?<old>'`), except the historical
   sprint docs.
   Open a PR into the new branch.
2. Before merging, replace the old branch with the new one in the environment's
   deployment branch rules (**Settings → Environments → threadnest**): add
   the new rule and delete the old one together. The merge's own push can then
   deploy, and the old branch can't. Never keep both rules: the old branch still
   carries release code that accepts it, and `configure_cd.py` refuses to run
   with two rules.
3. Merge the PR and watch the first release from the new branch.

The permissions policy is scoped to the existing ECR repository, server API stack,
cluster, CD task families, the API and migration execution roles and the API task role. It can pass that task role and read its policies, but not
change them: before publishing, each release checks that the role allows only post
photos.
Frontend permissions are restricted to the Tokyo app's `preview` environment.
It cannot read Secrets Manager values, run the bootstrap task, change IAM policies,
or update the foundation and server stacks. `DescribeTaskDefinition` and ECR registry
login use wildcard resources because those operations do not support narrower
resource permissions. Task registration is limited to the two CD families.

The server stack continues to own the original definitions and execution
roles. Routine releases register new definitions in `threadnest-demo-cd-api` and
`threadnest-demo-cd-migrate`, cloning baseline configuration and replacing the image.
This leaves bootstrap unchanged and avoids granting the deployment role permission
to pass its master-secret execution role. CloudFormation still owns the public
service and records its active task definition parameter; baseline stack outputs
are not the active release pointers.

## Configure or repair access

Prerequisites: the existing foundation, server and server API stacks, an authenticated
local AWS profile with setup permissions, and GitHub CLI access to manage this
repository's environment. Run from the repository root:

```powershell
& ./backend/venv/bin/python -m pip install -r scripts/requirements-deployment.txt
& ./backend/venv/bin/python scripts/configure_cd.py --account-id YOUR_ACCOUNT_ID
```

The default operation renders complete policies into ignored `.memory/cd/` and
validates both with IAM Access Analyzer. It also checks that the role covers the
current CloudFormation ECS service provider's read/update action requirements.
This catches permissions used internally by the provider, such as rollout listing
and deployment/revision reads, which are not visible in the release helper's SDK
calls. Those reads are scoped to this service and its rollout/revision ARNs.
The default operation does not attach policies or change GitHub.
Inspect `trust.json` and `permissions.json`, then apply the validated configuration:

```powershell
& ./backend/venv/bin/python scripts/configure_cd.py --account-id YOUR_ACCOUNT_ID --apply
```

Applying first installs the branch restriction, then creates/reuses the GitHub OIDC
provider, creates/updates this setup's tagged role, attaches the validated policy,
and sets the two environment variables. Other deployment branch rules or an
existing role not owned by this setup cause the helper to stop rather than adopt
unexpected access. Keep this administrative setup outside the release workflow.
Re-run after deliberately replacing AWS stacks, execution roles or the API task role because their
concrete ARNs change.

IAM Access Analyzer validation returned no findings for the permissions policy.
For the trust policy it returned `CONFIRM_AUDIENCE_CLAIM_TYPE` (suggestion) and
`SPECIFIC_GITHUB_REPO_AND_BRANCH_RECOMMENDED` (warning). The audience already uses
single-valued `StringEquals`; the subject is exact, without a wildcard, and the
GitHub environment provides the branch restriction. Revalidate after policy edits.

The baseline SDK action analysis can be reproduced without uploading a policy:

```sh
DISABLE_IAM_POLICY_AUTOPILOT_TELEMETRY=true uvx iam-policy-autopilot@0.5.0 generate-policies /absolute/path/to/threadnest/scripts/release_aws.py --region ap-southeast-1 --account YOUR_ACCOUNT_ID --service-hints sts ecr ecs cloudformation --pretty
```

That output is a baseline: it does not infer Docker's ECR push permissions or the
CloudFormation resource provider's ECS calls. The committed policy template scopes
those operations to the discovered deployment and excludes unused broad grants.

## Local validation and first release

```powershell
& ./backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
actionlint .github/workflows/ci.yml
& ./backend/venv/bin/python scripts/release_aws.py --profile threadnest --account-id YOUR_ACCOUNT_ID --revision FULL_COMMIT_SHA --check-only
```

`--check-only` verifies identity and existing stack metadata. It does not push an
image, register a task, run migrations, or change traffic. Release safety tests
replace the AWS/Docker boundaries and cover account/revision guards, failed
migrations, timeout cleanup, image identity, and preservation of service parameters.

After review and merge into `sprint/10`, open GitHub Actions, select the **CI** push
run, and follow **Deploy sprint 10 backend**. Expect migration/startup and the
managed rollout to take several minutes. The first hosted run verifies actual
OIDC trust and all runtime permissions; do not substitute a local dry run for it.

## Failure and rollback

- **CI failure:** deployment is skipped; inspect the failing validation job.
- **OIDC denied:** verify the environment branch rule, repository subject format,
  audience, role ARN, and account variable. Never widen trust to all branches to
  bypass an error.
- **Migration failure:** the existing service stays selected. Inspect migration
  logs and prepare a compatible forward fix.
- **Service update failure:** ECS goes back to the working version by itself, and the
  CloudFormation waiter fails rather than reporting a successful release. In the
  rehearsal this took about eight minutes, and the API can be down for that long.
- **Health failure after update:** the workflow fails; inspect the service before
  choosing an explicit rollback or forward fix.

The previous API task ARN is recorded before migration. To roll back application
code, update the service stack's `ApiTaskArn` to that compatible previous ARN,
reusing its template and other parameters. Do not automatically downgrade the
schema. The original manual deployer's `all` stage creates a separate release
from its own image and task stack; it is not a retry of a GitHub deployment.

For a temporary deployment pause, use GitHub environment configuration or remove
the role's trust, rather than deleting the running database. Removing the CD role
and environment does not clean up the application deployment. Conversely, normal
AWS cleanup must account for the extra CD task-definition revisions; stale
revisions and ECR images are retained for explicit review and cleanup.

## Scope

The backend stage releases the API on the [single server](one-server.md); the frontend stage publishes
Next.js to Tokyo Amplify `preview` after it succeeds. Initial infrastructure and
hosting setup remain administrative operations. The pipeline does not provision
Redis, rotate secrets, or promise production availability. The setup itself is described in the
[AWS guide](README.md). GitHub artifact retention is one day; ECR images and
registered task-definition revisions have their own lifecycle.

References: [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws),
[deployment circuit breaker](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html),
[ECR push permissions](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-push-iam.html).
