---
tags: [threadnest, roadmap]
---
# Roadmap

Source of truth: `docs/product/sprints.md` for plans, `docs/product/PRD.md` for requirements P1 to P12. This table is a map, last checked 23 December 2026.

| Sprint | Outcome | Notes |
| --- | --- | --- |
| 1 | Accounts, posts, AWS deploy | [[Auth and sessions]], [[Deploys and AWS]] |
| 2 | Paged feeds | [[Feeds and pagination]] |
| 3 | Likes and comments | [[Likes and comments]] |
| 4 | Profiles, follows, Following feed | [[Follows and private accounts]] |
| 5 | Activity | [[Activity]] |
| 6 | Rate limits, operator hide | [[Moderation and rate limits]] |
| 7 | Email verification, password recovery | [[Auth and sessions]] |
| 8 | Private accounts | [[Follows and private accounts]] |
| 9 | Photos in posts | [[Photos]] |
| **10** | **One server** | Live since 22 December 2026, old setup removed. Certificate renewal and cost still to check. [[Deploys and AWS]] |
| 11 | Pilot and review | Planned as S11-01 to S11-04. Needs hosted email and `GATEWAY_SECRET` first. |
| 12 | Short videos | Planned as S12-01 to S12-04: browser uploads straight to S3. The pilot review confirms it. |

**Carried over:** hosted email, `GATEWAY_SECRET` on the hosted app, and the deployment alarm that counts scanner 404s. See [[Gotchas]].

Reviews of Sprints 3 to 10 are in `docs/sprint-N-summary.md`; Sprint 10’s is a draft.
