# Threadnest AWS demo

This deploys the modular monolith to Singapore (`ap-southeast-1`) using ECS
Express Mode on Fargate and private RDS PostgreSQL. AWS supplies an HTTPS hostname;
a domain is optional. Frontend hosting and deployment use
[Amplify Gen 3 in Tokyo](frontend-deployment.md); Redis is not provisioned.

## Current demo

API docs: https://th-9fd1d55b3927448886414debda46cddf.ecs.ap-southeast-1.on.aws/docs

Deployed on 2026-12-18. Foundation, tasks and service stacks reached
`CREATE_COMPLETE`. Bootstrap and migration jobs exited successfully. Live HTTPS
checks passed for readiness, registration, login, current user, post ownership
and draft privacy. Temporary verification posts were deleted; two synthetic test
accounts remain. Register your own account in the new AWS database.

The local resolver initially cached NXDOMAIN during provisioning. Google and
Cloudflare public DNS resolved the endpoint; live checks used that verified
address while keeping HTTPS hostname and certificate verification enabled.
No local DNS settings were changed.

## Architecture and ownership

```mermaid
flowchart LR
    Browser -->|HTTPS| Express[Express managed ALB]
    Express --> API[Fargate API]
    API -->|verified TLS| RDS[(Private RDS PostgreSQL)]
    ECR[ECR immutable image] -.-> API
    Secrets[Secrets Manager] -.-> API
    API -.-> Logs[CloudWatch logs]
```

The three CloudFormation stacks deliberately separate persistent resources from
release configuration and public traffic:

| Template | Responsibility |
| --- | --- |
| `foundation.json` | Dedicated VPC, two public and two private subnets, internet gateway, task/database security groups, private encrypted PostgreSQL, generated secrets, a private S3 bucket for post photos, ECR, ECS cluster and seven-day task logs |
| `tasks.json` | API, migration and bootstrap definitions using the same immutable image digest; separate execution roles scope each task's injected secrets, and one task role lets the API reach post photos |
| `service.json` | Express infrastructure role and HTTPS service, created only after database jobs succeed |

The database subnet group spans two AZs, while the database is **Single-AZ**.
One API task runs with 0.25 vCPU and 512 MiB RAM. Express can temporarily run more
than one task during a deployment. This configuration is a small demo, without
production high availability.

Public subnets let Fargate reach ECR, Secrets Manager and CloudWatch using task
public IPs, avoiding a NAT Gateway. Task public IPs do not grant inbound access:
our additional task security group has no ingress rules, while Express manages
ALB-to-API ingress. PostgreSQL accepts port 5432 only from the task group; its
private subnets have no internet route. Express owns its ALB, listener, certificate,
managed security groups and scaling policy; do not independently recreate them.

The API container runs as the image's non-root user with a read-only filesystem.
`/health/live` checks the process; `/health/ready` checks the database and returns
a sanitized 503 on failure. Database connection acquisition, connection attempts
and statements have bounded timeouts. Readiness does not demand one exact migration
revision: this lets compatible old/new API revisions coexist during rollout.

## Database identities and secrets

The one-time bootstrap task alone receives the RDS-managed master password. It
creates `threadnest_migrator` as the schema owner and `threadnest_app` as a data-only
login. The migration task runs Alembic as the migrator and grants the API access
to application model tables and their sequences. The API cannot create schema
objects or modify `alembic_version`. Neither normal API tasks nor migration tasks
receive the master secret. Fargate's execution roles pull images, read the
appropriate secrets and send logs.

Only the API has an AWS task role, `ApiTaskRole`. It can read, write and delete
objects under `posts/` in the photo bucket, and nothing else: it cannot list the
bucket. Migration and bootstrap tasks have no task role. The Guard rules check
this in the template, and every release checks the live role and refuses any other
role, policy or attached managed policy.

Credentials are generated in Secrets Manager and injected into tasks. PostgreSQL
passwords use `PGPASSWORD`, so connection URLs contain no password. Both database
jobs and API tasks require `PGSSLMODE=verify-full` with the public regional RDS CA
bundle in `backend/certs/`. That bundle is the only PEM file allowed by the Docker
context. To rotate a secret, update the matching database password first and
replace affected tasks; injected environment values do not refresh in place.

The Express infrastructure role uses AWS's required managed policy. ECR token
retrieval requires a wildcard resource; image-pull access is scoped to this
repository, and secret/log access is scoped to this deployment.

## Validate and test before creating cloud resources

From the repository root, with Docker running:

```powershell
& ./backend/venv/bin/python -m unittest discover -s backend/tests -t backend -v
uv run --python 3.12 --with-requirements infra/aws/requirements-validation.txt python scripts/validate_aws.py
docker buildx build --platform linux/amd64 --load --tag threadnest-backend:aws-demo ./backend
python3 scripts/smoke_aws_database.py --image threadnest-backend:aws-demo
```

The role smoke test uses disposable containers, a private Docker network and random
credentials. It verifies bootstrap, migrations, registration, login, posts, draft
privacy, denied API DDL/migration-history writes, and healthy/unhealthy readiness.
It removes only the resources it creates. The regular Compose smoke check remains
in CI as well. CI also validates CloudFormation without needing AWS credentials.

The local linter checks resource schemas. CloudFormation Guard checks the project's
private/encrypted database, private/encrypted photo bucket, API task role,
retention, read-only task, ingress and scaling constraints. These checks do not prove runtime AWS permissions or network behavior;
CloudFormation's account-aware pre-deployment validation runs separately during
deployment, followed by live application checks.

## Deploy

Use a temporary AWS CLI login profile and verify the intended account. No long-lived
keys or AWS credentials belong in the repository. The CLI helper requires an
explicit expected account ID and refuses an identity mismatch. Foundation
creation also requires an active Free Plan; the helper never upgrades the account.

```powershell
aws sts get-caller-identity --profile threadnest
python3 scripts/deploy_aws.py --account-id YOUR_ACCOUNT_ID --stage all
```

`all` assumes the named local Linux image has already passed the checks above.
It creates/updates the foundation, publishes that image, resolves its digest,
creates task definitions, bootstraps a new database, migrates, then deploys the
HTTPS service. It stops on any job failure. The same digest runs migrations and
serves API traffic. The first database creation can take several minutes. The helper checks ECS,
load-balancer and autoscaling service-linked roles before provisioning, and waits
briefly when it creates them. These account-level roles remain shared prerequisites
and are not deleted with the app.

For learning and diagnosis, stages are also available separately:

1. `--stage foundation` creates the base resources, including billable RDS.
2. `--stage image` pushes `--image` and prints its immutable ECR digest URI.
3. `--stage tasks --image-uri ECR_URI_AT_SHA256` defines jobs and the API.
4. `--stage bootstrap` initializes database logins; use only for first setup or explicit role repair.
5. `--stage migrate` applies schema migrations and grants.
6. `--stage service` creates/updates public traffic using the prepared API task.
7. `--stage status` reports the AWS-provided endpoint and service ARN.

The default stage is `status`, a read-only check. Parameters `--profile`, `--prefix`
and `--postgres-version` are available. The region is intentionally restricted
to Singapore because networking, CA trust and cost assumptions were checked there.
The PostgreSQL minor version must be available for `db.t4g.micro` in that region.

For an existing service, `all` skips master bootstrap and runs migrations using the
migrator account. If first setup was interrupted, run bootstrap/migrate explicitly
before the service stage. A service-stage command is an explicit operator action;
use `all` to enforce the normal migration-before-service order automatically.

The API starts with an empty AWS database. Local accounts and data are not uploaded.
Open the endpoint's `/docs`, register a new test account, log in, and authorize with
the token alone. Check two users cannot edit each other's posts or see private drafts.

Initial infrastructure deployment remains manual. For routine releases, the
[continuous deployment workflow](continuous-deployment.md) promotes the tested
image after successful `sprint/9` push checks, using a branch-restricted GitHub
environment and OIDC. It becomes active when merged into that branch. PRs never
receive deployment credentials; no permanent AWS keys are stored in GitHub.

## Add photo storage to the existing demo

Applied to the demo on 22 December 2026. For another account, run these steps only
with approval, before the first release that needs them. That release stops with
"Create the photo bucket and API task role first" if they were skipped.

1. Create the bucket. Use the CLI, not `--stage foundation`, which insists on an
   active Free Plan. Review the change set before executing it: it must only
   **add** `MediaBucket` and `MediaBucketPolicy`. Stop if it touches the database.

   ```powershell
   aws cloudformation deploy --profile threadnest --region ap-southeast-1 --stack-name threadnest-demo-foundation --template-file infra/aws/foundation.json --capabilities CAPABILITY_IAM --tags Project=Threadnest Environment=demo --no-execute-changeset
   ```

   Keep `--tags`: without it the CLI clears the stack's tags, which also changes
   the database.

   The command prints how to view the change set. Execute that same one with
   `aws cloudformation execute-change-set`.
2. Do the same, tags included, for `threadnest-demo-tasks` with
   `infra/aws/tasks.json`. It must
   add `ApiTaskRole` and replace `ApiTask`. The preview also lists the three
   execution roles, where only `Metadata` may change, and the other two tasks as
   `Conditional`. Their ARNs must be the same afterwards.
   The running service is unaffected, because releases use their own task family.
3. Let the release identity pass and inspect the new role: run
   `scripts/configure_cd.py` without `--apply`, review the policy, then run it
   with `--apply` ([details](continuous-deployment.md#configure-or-repair-access)).
   `--apply` stops if the GitHub environment still allows another branch.
4. Run `scripts/release_aws.py --check-only`, which now also checks the role.
5. Skip this if the account already has a budget that emails you; the demo account
   does, so this stack was not created there. Otherwise create the budget alert with
   the agreed amount. The address stays out of Git.

   ```powershell
   aws cloudformation deploy --profile threadnest --region ap-southeast-1 --stack-name threadnest-demo-budget --template-file infra/aws/budget.yaml --parameter-overrides MonthlyUsd=AMOUNT AlertEmail=ADDRESS
   ```

   It covers the whole account and emails at 80% and 100% of actual cost and at
   100% of forecast cost, before credits.
6. After the release, upload a photo to a post and check it loads for another
   member, then delete the post and check the object is gone from the bucket.

## Costs and lifecycle

Budget for approximately USD65–80 per continuously running month at low traffic,
before credits, taxes and unexpected egress; this is a planning estimate, not a cap.
The main costs are RDS, Fargate, ALB, public IPv4, secrets, logs and ECR. A one-week
lab is roughly USD15–20. Keep a USD25 first-lab usage target and check actual credit
consumption. AWS Budgets alerts are delayed notifications and do not stop resources.
Budget cost types exclude credits/refunds so credit-covered usage stays visible.

Photos add a small amount. Singapore S3 Standard prices, read from the AWS Price
List on 2026-12-22:

| New monthly cost | Rate in USD | Example: 2,000 photos of 0.5 MB, each opened 50 times |
| --- | --- | ---: |
| Photo storage | 0.025 per GB-month | 0.03 |
| Uploads | 0.005 per 1,000 | 0.01 |
| Photo views | 0.004 per 10,000 | 0.04 |
| Download traffic | 0.12 per GB after the account’s free 100 GB | 0.00 (50 GB), or 6.00 if the free part is used up |
| Task role and budget alert | none | 0.00 |

Traffic is the part that grows. S3 serves photos directly, so the API's rate
limits don't cap how often a signed link is opened in its 5 minutes.

Check the Billing console for the **actual** Free Plan expiration and credit
balance. Credits do not make these resources permanently free. Export useful data
before the Free Plan expires. CloudTrail event history provides recent management
events; no separate durable audit trail is provisioned for this demo.

Sources: [Express resource defaults](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-work.html),
[Singapore Fargate prices](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonECS/current/ap-southeast-1/index.json),
[Singapore RDS prices](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/ap-southeast-1/index.json),
[Singapore ALB prices](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSELB/current/ap-southeast-1/index.json),
[public IPv4 prices](https://aws.amazon.com/vpc/pricing/).

## Image scan follow-up

The initial ECR scan found 22 HIGH OS-package findings. Applying the available
Debian runtime updates reduced the release image's scan to 13 HIGH, 25 MEDIUM and
1 LOW finding, with no CRITICAL findings reported on 2026-12-18. The remaining
HIGH findings are in the Debian `krb5` and `sqlite3` source packages. These counts
are scanner observations for this release, not a complete application security
assessment. Track patched upstream packages/base images and resolve or assess the
remaining findings before production use. The app uses password-authenticated,
verified-TLS PostgreSQL; it has no SQLite database upload or processing feature.

ECR scans individual architecture manifests inside the pushed image index. The
first release's updated amd64 manifest is
`sha256:1d6378e1e8bab5c78947cbdf064ed1b41ee0f794cf15a27ca89aa2dd18c42a28`;
its deployment index is
`sha256:cff8741f91812bd87d701b11c7e1d5c2fa32ec4f03efe9ca5375a9308a0e79f8`.
Recheck findings when promoting a new image rather than reusing these counts.

## Rollback and cleanup

Retain the previous working image digest before every release. To roll back code,
deploy that compatible digest to the tasks stack and then the service stack.
Do not downgrade the database automatically. Keep changes compatible with the live
schema and the ownership/draft rules described in
[the rollout guide](../../backend/docs/post-ownership-rollout.md).

Cleanup is deliberately manual because it deletes data:

1. Stop deployment jobs and verify which stack/resources belong to this demo.
2. Delete the **service stack first** and verify its Express-managed ALB, target
   groups, tasks and associated public IPs are removed. Scaling tasks to zero
   does not remove load-balancer costs.
3. Delete the tasks stack after no task still uses its definitions or roles.
4. Back up the database, decide which data to retain, and explicitly disable RDS
   deletion protection only when database removal is authorized.
5. Delete the foundation. The photo bucket is retained with its files: empty and
   delete it by hand once nobody needs them. RDS uses a final snapshot, so its stored data is not
   silently destroyed. Application/migration/JWT secrets and ECR are retained after a successful
   deployment; failed initial creations clean them up automatically.
6. Inventory and explicitly remove any unneeded retained snapshots, automated
   backups, secrets, photo buckets, image repositories and log groups; retained resources may
   still cost credits. Do not delete shared account service-linked roles or
   another project's resources.

Exports prevent deleting the foundation while dependent stacks import it. Check
CloudFormation imports before modifying or removing exported values. RDS stop is
not permanent cleanup: storage still bills, and RDS automatically restarts after
seven days. Removing this deployment must preserve native and Docker-local data.
