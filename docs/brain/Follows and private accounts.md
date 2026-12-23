---
tags: [threadnest, backend, feature]
---
# Follows and private accounts

Code: `backend/app/routers/users.py`.

A `follows` row **always means approved**. Pending requests live in `follow_requests`, so forgetting a filter can't leak posts to someone who only asked.

| Action | Result |
| --- | --- |
| Follow a public account | A follow |
| Follow a private account | A request, shown in the owner's [Activity](Activity.md) |
| Approve | The request is deleted first, then the follow is added, so racing approvals add one |
| Go private | Existing followers stay |
| Go public | Every pending request becomes a follow |
| Remove a follower | They lose access at once |

- `follow()` locks the owner's row, so a request can't cross with a switch to public. The lock is `FOR NO KEY UPDATE` (`key_share=True`): with a plain `FOR UPDATE`, two members following each other at once deadlocked and one got a 500.
- A private profile shows name, picture and counts. Its posts and both lists are a 403 for anyone not approved.
- "Public" still means members only. Guests read nothing.
- `readable_by()` uses a single `IN`. The first version, with two `EXISTS`, was about five times slower (9.88 ms against 2.03 ms). Measure before rewriting it: `backend/docs/private-accounts.md`.

Related: [Visibility rules](Visibility%20rules.md), [Decisions](Decisions.md).
