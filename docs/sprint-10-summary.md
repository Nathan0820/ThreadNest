# Sprint 10 review

**Closed on 23 December 2026.** The project ended here. The site then moved to free hosting on [Vercel](../infra/vercel.md), so the AWS results below are a record.

Sprint 10 moved Threadnest to one small server, as set out in the [sprint plan](product/sprints.md#sprint-10--one-server). The API, PostgreSQL and HTTPS now run on a single `t4g.small`, live since 22 December 2026. The website stays on Amplify at the same address, and photos stay in S3. The estimated cost is about USD 25 a month, against USD 65–80 before.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S10-01 · Describe the server | One template holds the server, an encrypted data disk that outlives it, PostgreSQL 18, Caddy and a backup bucket. Only ports 80 and 443 are open, and there is no SSH. | cfn-lint and Guard pass, and deliberately broken templates are rejected. At the planned memory limits, 24 large uploads and 130 sign-ins all succeeded. |
| S10-02 · Release to it and look after it | A release migrates the database, then updates the API. ECS puts the old version back if the new one isn’t healthy. A nightly job keeps 14 days of backups, and five alarms send email. | A broken update rolled itself back, and a backup made by hand restored with matching tables. The first scheduled backup arrived on 23 December. |
| S10-03 · Move | Rehearsed with a copy of the live data, then moved the same day. | All 12 tables matched in row count and checksum, and the hosted check passed. The old setup was removed on 23 December. |

Also delivered: an audit of the app fixed a deadlock when two members follow each other at once, text that PostgreSQL can’t store, and several screens that showed old state ([#103](https://github.com/Nathan0820/ThreadNest/pull/103)).

Changes from the plan:

- **Videos moved out, now to Sprint 12.** The move closes as its own piece of work, and the pilot comes before videos.
- **The move didn’t wait for the first scheduled backup or certificate renewal.** The app has no users yet, so both are checked on the live server instead.

## Rehearsal

| Test | Result |
| --- | --- |
| Copy the live database, then restore it | 66 and 25 seconds; all 12 tables matched |
| Back up the server, then restore it | 25 and 61 seconds; all tables matched |
| Release a broken API | ECS restored the working version in about 8 minutes |
| Turn the server off for ten minutes, twice | API ready 29 and 54 seconds after starting it, with all 13 API checks passing |

It found two faults, both fixed before the move:

- **Jobs couldn’t write logs.** The backup worked, but the backup and disk alarms had nothing to read ([#106](https://github.com/Nathan0820/ThreadNest/pull/106)).
- **The server alarm was late.** It went off 11 min 27 s after a shutdown, when the server was already back. It now takes 7 min 12 s ([#107](https://github.com/Nathan0820/ThreadNest/pull/107)).

## Move and hosted check

The final copy took 71 seconds and the restore 46. [The first `sprint/10` release](https://github.com/Nathan0820/ThreadNest/actions/runs/51030803216) deployed `e96fb9c` on the first attempt. All 12 checks then passed through the hosted site’s gateway, using two existing demo accounts:

1. Both sign in with their old passwords, and a guest is refused.
2. The feed loads, and a post from before the move is there.
3. One member uploads a photo and publishes a post with it. The other sees the post and opens the photo.
4. The other member can’t delete that post. Its author can, and the photo goes too.

Afterwards all five alarms were OK, a fresh backup was made by hand, and the old database was stopped.

This check did not click through the pages or open a photo from before the move.

The same 12 checks passed again on 23 December, after the old setup was removed. A release now takes about 12 minutes instead of 19, because the backend part fell from 12 minutes to 4. Changes to documents only are set up to skip the checks and the release ([#112](https://github.com/Nathan0820/ThreadNest/pull/112), [#114](https://github.com/Nathan0820/ThreadNest/pull/114)).

## Backend lesson

**An alarm isn’t proven until the thing it watches has failed.** Both faults passed every template check and showed up only when the server ran jobs or was switched off. A server that is off sends no readings, and CloudWatch kept relying on the last healthy ones. The alarm now counts a missing minute as a failure.

One server also changes releases: two copies of the API can’t share a port, so the old one stops before the new one starts. A bad release can take the API down for about eight minutes.

## Checks at the close

| Check | When | Result |
| --- | --- | --- |
| The first scheduled backup arrives | After 03:00 on 23 December | Yes, 35 seconds after 03:00. That file wasn’t test-restored. |
| The certificate renews itself; the current one ends on 28 December | About 26 December | Not checked. The site moved to Vercel first. |
| The old setup is removed ([#109](https://github.com/Nathan0820/ThreadNest/pull/109)) | By 29 December, when AWS restarts the old database | Done on 23 December. AWS removed the load balancer and its addresses with the service. A final snapshot of the database is kept for a few weeks. |
| The first full week’s cost, against the estimate | After a full week without the old setup | Not measured, for the same reason. |

`GATEWAY_SECRET` is set on Vercel, so the per-address limits now work. Hosted email, the [pilot](product/sprints.md#sprint-11--pilot-and-review) and videos were not done.
