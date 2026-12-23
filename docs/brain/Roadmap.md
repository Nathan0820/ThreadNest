---
tags: [threadnest, roadmap]
---
# Roadmap

Source of truth: `docs/product/sprints.md` for plans, `docs/product/PRD.md` for requirements P1 to P12. This table is a map, last checked 23 December 2026.

| Sprint | Outcome | Notes |
| --- | --- | --- |
| 1 | Accounts, posts, AWS deploy | [Auth and sessions](Auth%20and%20sessions.md), [Deploys and AWS](Deploys%20and%20AWS.md) |
| 2 | Paged feeds | [Feeds and pagination](Feeds%20and%20pagination.md) |
| 3 | Likes and comments | [Likes and comments](Likes%20and%20comments.md) |
| 4 | Profiles, follows, Following feed | [Follows and private accounts](Follows%20and%20private%20accounts.md) |
| 5 | Activity | [Activity](Activity.md) |
| 6 | Rate limits, operator hide | [Moderation and rate limits](Moderation%20and%20rate%20limits.md) |
| 7 | Email verification, password recovery | [Auth and sessions](Auth%20and%20sessions.md) |
| 8 | Private accounts | [Follows and private accounts](Follows%20and%20private%20accounts.md) |
| 9 | Photos in posts | [Photos](Photos.md) |
| **10** | **One server** | Live since 22 December 2026, old setup removed. Certificate renewal and cost still to check. [Deploys and AWS](Deploys%20and%20AWS.md) |
| 11 | Pilot and review | Planned as S11-01 to S11-04. Needs hosted email and `GATEWAY_SECRET` first. |
| 12 | Short videos | Planned as S12-01 to S12-04: browser uploads straight to S3. The pilot review confirms it. |

**Carried over:** hosted email, `GATEWAY_SECRET` on the hosted app, and the deployment alarm that counts scanner 404s. See [Gotchas](Gotchas.md).

Reviews of Sprints 3 to 10 are in `docs/sprint-N-summary.md`; Sprint 10’s is a draft.
