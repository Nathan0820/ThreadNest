# Sprint 7 account access

Notes from the Sprint 7 backend exercise: why an emailed link must be used up
in one statement, whether recovery timing gives accounts away, and why a reset
needs no session list.

## Single-use links under concurrency

A link is a random 32-byte token. Only its SHA-256 is stored, in
`account_tokens`. `use()` in `app/account_tokens.py` spends it with one
statement:

```sql
UPDATE account_tokens SET used_at = now()
WHERE token_hash = :hash AND purpose = :purpose AND used_at IS NULL AND expires_at > now()
RETURNING user_id
```

Postgres locks the row for the update. A second request waits, rechecks
`used_at IS NULL` against the committed row, and matches nothing.

**PostgreSQL 18** (recorded 21 December 2026 in a throwaway
`postgres:18-bookworm` container on a laptop, since removed). Each trial starts
50 threads together on one fresh token; 20 trials per option.

| Option | Requests that used the token, per trial |
| --- | --- |
| Atomic `UPDATE … RETURNING` (shipped) | exactly 1, every trial |
| `SELECT` the live row, then `UPDATE` it | 33–50, mean 47.8 |

With read-then-write, almost every request sees the row before anyone marks it
used, so one reset link could set many passwords. The atomic statement costs a
median of 1.28 ms (p95 2.05 ms) over 500 sequential uses.

`/password-reset` first runs a plain `SELECT` against the same filter. It's only
a cheap guard, so made-up tokens never cost an Argon2 hash. The `UPDATE` above
still decides who wins.

## Does recovery timing reveal accounts?

`/password-recovery` returns the same 202 body for every email. Only verified
addresses get a token row and an email. The email is sent in a FastAPI
background task after the response, so a slow provider doesn’t slow the answer.

Measured against the same Postgres with uvicorn and an SMTP server that waits
1 second before greeting. 100 requests each, alternating:

| Email | Median | p95 |
| --- | ---: | ---: |
| Verified (token stored, email sent) | 5.1 ms | 10.3 ms |
| Unknown (nothing stored or sent) | 4.3 ms | 10.5 ms |

There was one distinct response body across all 200 requests. The 1-second
mail delay doesn’t show. The remaining ~0.8 ms median gap is the token insert
and commit. That's well inside network jitter for a remote caller, and the
per-email and per-address limits (3 and 10 per 15 minutes) cap how many
samples anyone gets. Sending inline would have added the provider's full
delay to verified addresses only.

## Ending old sessions without a session table

Access tokens carry an `account` claim, an HMAC of the password hash
(`security.py`). A reset writes a new Argon2 hash, so every earlier JWT fails
that check on its next request. No denylist, session table or extra lookup is
needed. The trade-off is that the reset ends *every* session, including the
device that asked for it. The web app then signs in again with the new password
straight away.

## What deletion removes

Foreign keys cascade likes, comments, follows, activity and `account_tokens`.
Posts are deleted explicitly, because `posts.author_id` is `RESTRICT`.
Moderation rows are `SET NULL` and stay for the audit log. Rate-limit counters
aren't foreign keys, so deletion removes the account's per-account and
per-email keys itself. `tests/test_account_deletion.py` checks every column that
points at `users`, so a future table can't be missed.

## Hosted email

Not in Sprint 7. The hosted API had no IAM task role, and the release
deliberately refused one (since Sprint 9 it accepts one for post photos only), while its security group allows only port 443. So
neither SES SMTP (port 587 and static credentials) nor the SES API (a task
role) works without loosening that. Hosted email moves to the hosting
decision before Sprint 9. Until then the hosted app runs without `SMTP_HOST`
and sends nothing. Mailpit (Compose) and the Playwright catcher cover the flow.
