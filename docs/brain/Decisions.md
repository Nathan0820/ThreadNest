---
tags: [threadnest, decisions]
---
# Decisions

| Decision | Why | Rejected |
| --- | --- | --- |
| Modular monolith, PostgreSQL only | One developer and a small pilot. Add a service only when a measured problem justifies it. | Microservices, Redis, queues |
| JWT in an HttpOnly cookie behind a gateway | Client JavaScript never holds a token | localStorage |
| Password-hash binding in the token | Ends old sessions without a session table | Session table |
| Cursor paging | New posts don't shift pages | Offset paging |
| Counts from grouped queries | Always correct and fast enough at this size | Stored counters |
| Stored `activities` table | 0.08 ms against 4.2 ms, and read state has a home | Building the list from three tables |
| Rate limits in PostgreSQL | Tasks share one count | Per-process memory, which allowed twice the limit on two tasks |
| Separate `follow_requests` | `follows` keeps meaning "approved" | A status column on `follows` |
| 404 for posts you can't see | Doesn't reveal that they exist | 403 |
| Verification doesn't block sign-in | Wouldn't lock out existing accounts | Blocking sign-in |
| Reports and mute dropped | Keeps the portfolio project focused | A reports queue (design screens 17 and 18) |
| Accounts are members-only, public or private | PRD P1 | Guest reading |
| Photos through signed links | The API never streams large files; videos will reuse it | Streaming through the API |
| Stay on AWS and add S3; keep the existing USD 25 budget alert | Decided for Sprint 9 | Moving hosts |
| One EC2 server on ECS | Planned for Sprint 10: about USD 25 a month instead of 65 to 80, with 2 GB of memory | Lightsail, which needs a permanent key; leaving AWS |

Details are in the "decision" paragraphs of `docs/product/sprints.md`. Related: [Follows and private accounts](Follows%20and%20private%20accounts.md), [Activity](Activity.md), [Auth and sessions](Auth%20and%20sessions.md), [Photos](Photos.md), [Moderation and rate limits](Moderation%20and%20rate%20limits.md).
