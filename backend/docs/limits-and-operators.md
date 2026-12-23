# Sprint 6 limits and operator controls

Notes from the Sprint 6 backend exercise: where rate-limit counts live, why the
counter must be one atomic statement, and what hiding posts costs the feed.

## Rate-limit storage

Each limit is one row, `rate_limits(key, hits, expires_at)`, keyed like
`login:email:maya@example.com` or `write:user:42`. `hit()` in
`app/rate_limits.py` counts an attempt with one statement:

```sql
INSERT INTO rate_limits (key, hits, expires_at) VALUES (:key, 1, :now + :window)
ON CONFLICT (key) DO UPDATE SET
  hits       = CASE WHEN rate_limits.expires_at > :now THEN rate_limits.hits + 1 ELSE 1 END,
  expires_at = CASE WHEN rate_limits.expires_at > :now THEN rate_limits.expires_at ELSE :now + :window END
RETURNING hits, expires_at
```

Postgres locks the row for the `DO UPDATE`, so concurrent attempts on one key
queue and each sees the count the previous one wrote. It commits at once, so
a failed sign-in still counts after the request raises.

**PostgreSQL 18** (recorded 20 December 2026 in a throwaway
`postgres:18-bookworm` container on a laptop, since removed). 50 threads start
together on one key with a limit of 10; 2,000 sequential hits for latency.

| Option | Result |
| --- | --- |
| Atomic upsert (shipped) | 10 of 50 allowed, every run |
| Read the count, decide, then write | 50 of 50 allowed in 5 of 5 runs (a 2 ms gap between read and write, standing in for real request work) |
| A counter in each API process's memory, 2 tasks behind the load balancer | 10 of 40 allowed with a limit of 5: each task counts only its own share |
| Upsert latency, same key / new keys | 1.5 / 1.8 ms median, 2.9 / 3.1 ms p95, nearly all of it the commit |

**Why Postgres and not memory or Redis.** Memory is free but wrong as soon as
there are two API tasks or a restart, which resets every count. Redis would
be faster and expire keys itself, but it is a new service to run and pay for,
and the project has none. Postgres is already there, shared by every task,
and 1.5 ms is small next to the 64 MiB Argon2 check the sign-in limit protects.

**Row growth.** 2,000 keys took 256 kB. Expired rows stay until their key is
hit again (noted as a `shortcut:` in the code); add a periodic
`DELETE FROM rate_limits WHERE expires_at < now` if the table passes a few
hundred thousand rows.

**The client address.** FastAPI sees only the Next.js gateway, so a
per-address limit there would put every member in one bucket. The gateway
forwards the first `X-Forwarded-For` entry with a shared `GATEWAY_SECRET`,
and the API trusts it only when the secret matches; without the secret the
per-address limits are skipped. Vercel sets that entry itself, so it can't
be forged there. Behind another proxy it could be, which would dodge the
per-address limit but not the per-email or per-account ones.

## Hidden posts and the feed

`Post.listed` (`published AND hidden_at IS NULL`) replaced `published` in
every query that decides what other members see. On 10,000 posts with 130
hidden, 27 of them among the 30 newest:

| Feed page 1 filter | Plan | Time |
| --- | --- | --- |
| `published` (before Sprint 6) | Sequential scan, top-21 sort | 1.22 ms |
| `published AND hidden_at IS NULL` | Same plan, one more filter | 1.20 ms |

The extra condition costs nothing measurable, and because it runs before
`LIMIT`, page 1 still holds 21 posts even though most of the newest are
hidden. No index was added: the posts feed has none yet, and a partial index
`(created_at, id) WHERE published AND hidden_at IS NULL` is the one to add
when the full scan passes about 50 ms.

## Operators

`is_operator` is a column, not a role table, because there is one role and
one permission. It can only be set by `scripts/set_operator.py`, so no API
bug can grant it. A hide writes the post change and its audit row in one
transaction, through a conditional `UPDATE ... WHERE hidden_at IS NULL`: of
two operators hiding at once, only the one that changed the row is logged.
Audit rows use `ON DELETE SET NULL`, so deleting the post or the operator
keeps the record.
