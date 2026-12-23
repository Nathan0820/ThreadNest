# One server

The plan is in [Sprint 10](../../docs/product/sprints.md#sprint-10--one-server).
The demo runs here, and releases come from `sprint/10`.

| Template | Holds |
| --- | --- |
| [server.yaml](server.yaml) | The server, its data disk and address, the backup bucket, PostgreSQL, Caddy, the nightly backup, and the task definitions for the API, migrations and bootstrap |
| [server-api.yaml](server-api.yaml) | The API service, created after the database has its logins and tables |
| [monitoring.yaml](monitoring.yaml) | The alarms |

[deploy_aws.py](../../scripts/deploy_aws.py) applies them. Stack stages only preview the
changes unless you add `--apply`.

Stack names: `threadnest-demo-server`, `threadnest-demo-server-api` and the existing
`threadnest-demo-monitoring`.

Both use the existing cluster, network, secrets, image repository, log group and
photo bucket from the foundation stack. [server.guard](server.guard) holds their
security rules, which `scripts/validate_aws.py` checks in CI.

## How it fits together

```text
website (Tokyo) --HTTPS--> Caddy :443 --> API :8000 --> PostgreSQL :5432
                                                  \--> photo bucket
```

- Containers reach each other through the server's own address, `172.17.0.1`. The
  security group opens only ports 80 and 443, so 8000 and 5432 stay private.
- The database connection has no TLS because it never leaves the server.
- PostgreSQL and Caddy keep their files on the data disk, `/data`. ECS won't start
  without that disk. Otherwise PostgreSQL would begin again with an empty database.
- Only the API can reach the photos. Containers can't use the server's own role,
  because its metadata service accepts one network hop.
- There is no SSH. Use Session Manager.
- CPU credits are `standard`: a long busy spell slows the server down instead of
  adding to the bill.

## Things that bite

- **Keep `MachineImage` at its previous value on updates.** A new one replaces the
  server while its disk is still attached to the old one, and the update fails.
- The API stops briefly in each release, because two copies can't share port 8000.
- Images must be ARM. CI builds and tests the backend image on an ARM runner.
- Port 80 must stay open: Let's Encrypt can use it to check the address.

## Turning on email and the gateway secret

The live server doesn't have these yet. The release branch must get this `server.yaml` in
step 5. Applying an older one later deletes both secrets, and the API then can't restart.

1. Make a Gmail account for the app. Turn on 2-step verification and create an app password.
2. Preview the server stack, then add `--apply`:
   `python3 scripts/deploy_aws.py --account-id ACCOUNT --stage server --mail-from ADDRESS --site-origin https://…amplify.app`.
   It must not replace the server, and it doesn't restart the API.
3. In the Secrets Manager console, open the secret from `MailPasswordArn`, choose
   **Retrieve secret value**, **Edit**, **Plaintext**, and replace everything with the app
   password, without spaces.
4. Give the website the gateway secret. This needs the packages in
   `scripts/requirements-deployment.txt`. Preview, then add `--apply`:
   `./backend/venv/bin/python scripts/configure_frontend.py --account-id ACCOUNT`.
5. Release. If the release branch doesn't have this `server.yaml` yet, merge it there now,
   which also releases. Otherwise choose **Re-run all jobs** on that branch's latest push
   run on GitHub. **Run workflow** doesn't deploy.
6. Check on the live site: verify a new account, recover its password and try the link
   twice. Then sign up six times from one address. The sixth must get 429, or the website
   isn't passing the secret on.

To replace either secret, change it in Secrets Manager and release again. After changing
the gateway secret, also repeat step 4. Until both sides match, only the per-address limits
are off.

## Releases

`scripts/release_aws.py` on this branch works only with the server stacks. It checks
that the image is ARM and matches the commit, checks the API's photo role, runs the
migration on the server, then updates `threadnest-demo-server-api`.

- A failed migration, or no free memory to start one, stops the release before the API
  is touched.
- If the new version doesn't become healthy, ECS puts the old one back and the release
  fails. Migrations are never undone, so they must work with the previous version too.
- In a new account, run `scripts/configure_cd.py` once the stacks exist.
- That role can run any container it registers on the server, which amounts to full
  access to the server. Only the release branch can use the role, so protect that branch.

## Nightly backup

At 03:00 Singapore time, `BackupTask` dumps the database and uploads the file to the
backup bucket, which deletes it after 14 days. The upload starts only if the dump
succeeded. The task can add backups but can't read them.

A backup needs 256 MB, and so does a migration. The server has room for one of them at
a time, so a release at 03:00 can fail to start its migration. Rerun the failed job.

To take a backup by hand, before risky work for example:
`python3 scripts/deploy_aws.py --account-id ACCOUNT --stage backup`.

## Restore a backup

A dump holds the tables, rows, owners and grants, but not the two logins. Bootstrap
creates those first, using the passwords in Secrets Manager. Everything written after
the dump is lost, so take a fresh backup first if the database still works.

Don't merge or release anything until the restore is finished.

1. Give the server stack the image the API runs now. The restore's own jobs use it, and
   the image registry keeps only the last ten:
   `python3 scripts/deploy_aws.py --account-id ACCOUNT --stage server --image-uri IMAGE`,
   then again with `--apply`.
2. Pick a file in the backup bucket and restore it:
   `python3 scripts/deploy_aws.py --account-id ACCOUNT --stage restore --dump FILE`.
3. Sign in and check a few posts. Once you're sure, drop the previous database.

The restore stops the API, renames the current database to `threadnest_until_…`, creates
an empty one, runs bootstrap, loads the dump all or nothing, runs the migrations and
starts the API again. If a step fails, the API stays off and the previous database is
still there under its new name. Fix the cause and run the command again.

To drop the previous database, open a Session Manager session and find the database
container with `sudo docker ps`:

```sh
sudo docker exec CONTAINER psql -U threadnestadmin -d postgres -c 'DROP DATABASE threadnest_until_…'
```

Photos aren't in the dump. A photo deleted after the dump stays deleted.

CI restores a dump on every pull request (`scripts/smoke_aws_database.py`). It makes the
dump with the template's own command, restores it into an empty database, and compares
every table's row count, owner and grants.

## Alarms

All of them email through the monitoring stack's topic.

| Alarm | Goes off when | Look at |
| --- | --- | --- |
| Availability | The site's health check fails for 3 of 5 minutes | Amplify, the API and the database |
| ServerDown | AWS's own server checks fail, or the server stops reporting, for 5 minutes | The server in the EC2 console; start or reboot it |
| CertificateExpiring | Under 36 hours left, or it stays unreadable (this takes longer than 15 minutes to show) | `WebTask` logs, and that port 80 is open |
| BackupMissing | No backup uploaded for 26 hours | `BackupTask` logs, and the schedule |
| DiskFilling | A disk was over 70% full at the last nightly backup | `BackupTask` logs say which disk |

- A failed 03:00 backup is reported at about 05:00.
- Disks are read once a night. A disk that fills within a day isn't caught early.
- BackupMissing starts in ALARM until the first backup, so run one by hand after setup.

## Every month

1. Take a backup by hand and check that it arrives.
2. Update the system in a Session Manager session, then reboot. The site is down for a
   few minutes.

   ```sh
   sudo dnf upgrade --releasever=latest -y && sudo reboot
   ```

3. Check for new versions of `postgres:18`, `caddy:2` and `amazon/aws-cli`. Change the
   tag and digest in `server.yaml` (PostgreSQL is there twice), open a PR, then apply
   the server stack through a change set. Keep `MachineImage` at its previous value.
   Set `ImageUri` to the image the API runs now, because the registry keeps only ten.
4. Check that all five alarms are OK.

Moving to a new major PostgreSQL version is separate work: it needs a dump and restore.

## Local test on 22 December 2026

The containers ran with the template's own settings inside a container held to
1,850 MB and 2 CPUs on an ARM laptop. Twelve members uploaded a 5.4 MB JPEG and then
an 8 MP WebP at the same time, while two sign-ins ran throughout.

| Container | Limit | Peak, including file cache |
| --- | ---: | ---: |
| API | 768 MB | 430 MB |
| PostgreSQL | 512 MB | 107 MB |
| Caddy | 96 MB | 50 MB |

All 24 uploads and 130 sign-ins succeeded, and the data survived a database restart.
Photos went to a local folder instead of S3. The certificate was a local one: the
Let's Encrypt settings were only checked for validity. A `t4g.small` earns CPU
credits for 20% of each of its 2 CPUs, so long busy spells will be slower than this.

The backup containers ran the same way against a stand-in for S3. A 400 MB file
uploaded with a 69 MB peak under the 160 MB limit. A dump without a database exits with
an error, so nothing is uploaded.
