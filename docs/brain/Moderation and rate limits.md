---
tags: [threadnest, backend, security]
---
# Moderation and rate limits

## Operators
- `users.is_operator` is set only by `backend/scripts/set_operator.py`, never through the API.
- `PUT /posts/{id}/hidden` needs a reason. Each real change writes one `moderation_actions` row in the same transaction; repeating the current state writes nothing.
- Operators open any published post by ID, never drafts, and get nothing extra in feeds.
- The audit log is a 404 for members. Code: `backend/app/routers/moderation.py`.
- Reports and mute were dropped on purpose. See [Decisions](Decisions.md).

## Rate limits
`backend/app/rate_limits.py` keeps fixed windows in PostgreSQL, so every API task shares one count. One atomic upsert per attempt; read-then-write let all 50 of 50 concurrent attempts through.

| What | Limit |
| --- | --- |
| Sign-in, per email | 5 in 15 minutes, cleared by success |
| Sign-in, per address | 20 in 15 minutes |
| Sign-up, per address | 5 an hour |
| Writes, per account | 60 a minute |
| Photos, per account | 30 an hour |
| Verification emails, per account | 3 in 15 minutes |
| Recovery | 3 per email, 10 per address, in 15 minutes |

- Write routes depend on `limit_writes` instead of `get_current_user`.
- A 429 carries `Retry-After`.
- Per-address limits need `GATEWAY_SECRET`. See [Gateway](Gateway.md).
- A new per-account key also belongs in account deletion. See [Data model](Data%20model.md).

More: `backend/docs/limits-and-operators.md`. Related: [Visibility rules](Visibility%20rules.md), [Auth and sessions](Auth%20and%20sessions.md).
