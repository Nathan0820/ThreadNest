# Operations

## Merge controls

The [integration branch ruleset](https://github.com/Nathan0820/ThreadNest/rules/29960558)
protects `main` and `sprint/1` to `sprint/10`. Changes go through a pull request. The four
required checks are the backend, Docker, AWS infrastructure and frontend jobs
listed in the [CI guide](../../backend/docs/ci.md). GitHub Actions must report
each result. Force pushes and branch deletion are blocked. No second reviewer
is required. The rules allow a passing PR to merge without updating its base.

Keep check names aligned with the ruleset. At setup, `main` did not yet contain
the workflow. Its first integration PR needs to include the workflow so the
required checks can run. Deployment jobs run after a merge to `sprint/10` and
are intentionally excluded from the required checks.

## Grant operator rights

Operators can hide and un-hide posts (see `backend/README.md`). To grant the
flag on AWS, open a Session Manager session on the server, find the API container with
`sudo docker ps`, and run this (add `--revoke` to remove it):

```sh
sudo docker exec CONTAINER python -m scripts.set_operator USERNAME
```

The app database role already has `UPDATE` on `users`.

## Monitoring

The separate `threadnest-demo-monitoring` stack in Singapore uses
[monitoring.yaml](monitoring.yaml). EventBridge invokes a Lambda every minute.
It requests the preview's public `/api/health` endpoint, which calls FastAPI
readiness and runs a PostgreSQL query. The probe requires HTTP 200, an OK body
and a revision. It does not log in or write application data.

| Alarm | Trigger | Response |
| --- | --- | --- |
| Availability | Fewer than one successful probe in three of five one-minute intervals, including missing results | Check the public endpoint and the server's readiness endpoint separately. If both work, inspect the EventBridge rule, Lambda errors and probe logs. |

The alarms for the server, certificate, disks and backup are in
[One server](one-server.md#alarms). The availability alarm can start in ALARM while the
first five minutes fill. All alarms send ALARM and OK transitions to the stack's SNS topic. Email
subscriptions are managed separately so addresses stay out of source control.
Each recipient must confirm the SNS subscription. Check subscription status
before relying on delivery. Probe logs expire after seven days.

To update the existing stack, preserve its current server ID, server address and site origin
unless the environment changes. Verify the AWS profile and region first.

```sh
aws --profile threadnest --region ap-southeast-1 cloudformation deploy \
  --stack-name threadnest-demo-monitoring --capabilities CAPABILITY_IAM \
  --template-file infra/aws/monitoring.yaml
aws --profile threadnest --region ap-southeast-1 cloudwatch describe-alarms \
  --alarm-name-prefix threadnest-demo-monitoring \
  --query 'MetricAlarms[].[AlarmName,StateValue,StateReason]'
```

## Budget alert

The demo account has a USD 25 monthly budget, created outside these templates. It
emails at USD 5, 15 and 25, and when the forecast passes 25. [budget.yaml](budget.yaml)
is for an account without one and is not deployed. Alerts can
arrive hours late and stop nothing. To stop the spending, stop
the server in the EC2 console: `deploy_aws.py --stage stop` stops only the API. The disks
and the address still cost a little. While the old setup exists, also follow its
[Rollback and cleanup](README.md#rollback-and-cleanup).

## Cost review on 19 December 2026

This covers the old setup. The server's estimate is in
[Sprint 10](../../docs/product/sprints.md#sprint-10--one-server-then-videos).

Cost Explorer returned `DataUnavailableException` for both the monthly and
recent daily queries. Actual spend, credits and month-over-month changes
remain unknown. The following is a partial estimate for 730 hours at the
Singapore on-demand rates returned by the AWS Price List API on the review date.

| Observed resource | Rate in USD | Monthly USD |
| --- | --- | ---: |
| One Linux x86 Fargate task | 0.25 vCPU at 0.05056/hour and 0.5 GB at 0.00553/hour | 11.25 |
| Single-AZ PostgreSQL db.t4g.micro | 0.025/hour | 18.25 |
| 20 GB gp3 database storage | 0.138/GB-month | 2.76 |
| Application Load Balancer | 0.0252/hour | 18.40 |
| Three public IPv4 addresses across the task and load balancer | 0.005/address-hour | 10.95 |
| **Estimated subtotal before rounding individual rows** | | **61.60** |

This excludes Amplify hosting, load balancer capacity, cross-region transfer,
extra rollout tasks, monitoring, logs, ECR, secrets, other usage, credits and
taxes. The probe adds about 43,800 requests per 730 hours, including calls
from the Tokyo frontend to the Singapore API. Check the first full billing
period before making commitments.

- No unattached EBS volumes or idle Elastic IPs appeared in Singapore or Tokyo.
  The observed public IPs were attached to the running service.
- ECS CPU averaged 6.03% and memory 11.67% over the sampled ten hours.
  Database CPU averaged 4.32%. Keep the existing small task and database until
  a longer sample captures peak traffic and deployment load.
- ECR had eight images and already expires images beyond ten. Keep rollback
  images. ECS task logs expire after seven days. The Tokyo preview runtime log
  group had no retention limit. Choose a retention period before logs build up.
- For a demo that stops being used, review the load balancer and database
  first. Together they account for much of the ongoing cost. Plan a backup and
  restore test before any teardown. This review left live data and capacity intact.
