# Threadnest on AWS

> **Record only.** The site moved to [Vercel](../vercel.md) on 23 December 2026. These guides describe
> the setup before that, and CI no longer deploys to it.

The backend runs on [one server](one-server.md) in Singapore (`ap-southeast-1`) and the
website on [Amplify in Tokyo](frontend-deployment.md). Releases are described in
[Continuous deployment](continuous-deployment.md), alarms and access in
[Operations](operations.md).

| Template | Holds |
| --- | --- |
| [foundation.json](foundation.json) | The network, generated secrets, the photo bucket, the image repository, the ECS cluster and seven days of task logs |
| [server.yaml](server.yaml), [server-api.yaml](server-api.yaml) | The server and what runs on it |
| [monitoring.yaml](monitoring.yaml) | The alarms |
| [budget.yaml](budget.yaml) | A budget alert, for an account without one. Not deployed here |

[deploy_aws.py](../../scripts/deploy_aws.py) applies all but the budget. Use a temporary
AWS login; no AWS credentials belong in the repository. CI checks the templates with
cfn-lint and the rules in `security.guard` and `server.guard`. That doesn't prove
permissions or network behavior in AWS.

## Database identities and secrets

Only the database container and the one-time bootstrap task get the administrator
password. Bootstrap creates
`threadnest_migrator`, which owns the tables, and `threadnest_app`, which can only read
and write data. Migrations run as the migrator. The API can't create tables or change
`alembic_version`.

Passwords and the signing key are generated in Secrets Manager and injected into the
tasks through `PGPASSWORD`, so no URL holds a password. To rotate a database password,
change it in the database first, then replace the tasks that use it.

## Photo storage

Only the API has an AWS role, `ApiTaskRole`. It can read, write and delete files under
`posts/` in the photo bucket, and can't list the bucket. Every release checks the live
role and refuses any other permission.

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

## Costs

Check the Billing console for the actual Free Plan end date and credit balance, and
export useful data before the plan ends. Budget alerts arrive late and stop nothing.

## Removing everything

This deletes members' data, so only do it when that is intended.

1. Copy the latest backup somewhere safe.
2. Delete `threadnest-demo-monitoring`, `threadnest-demo-server-api` and
   `threadnest-demo-server`, then `threadnest-demo-foundation`.
3. These are kept on purpose and may still cost money: the server's data disk, the
   backup and photo buckets, the secrets and the image repository. Delete them by hand.
