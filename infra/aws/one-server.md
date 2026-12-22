# One server

The plan is in [Sprint 10](../../docs/product/sprints.md#sprint-10--one-server-then-videos).
**These templates are not applied yet.** The demo still runs on the foundation, tasks
and service stacks. Releases (S10-02) and the move (S10-03) come next.

| Template | Holds |
| --- | --- |
| [server.yaml](server.yaml) | The server, its data disk and address, the backup bucket, PostgreSQL, Caddy, and the task definitions for the API, migrations and bootstrap |
| [server-api.yaml](server-api.yaml) | The API service, created after the database has its logins and tables |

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
