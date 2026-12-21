# Sprint 7 review

Sprint 7 delivered all four items in the [sprint plan](product/sprints.md#sprint-7--account-access). Members get a verification link when they register, can recover a lost password through an emailed link that works once, and a reset ends every old session. Deleting an account now also clears its rate-limit counters.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S7-01 · Email delivery and verification | Migration 0010 adds `users.email_verified_at` and `account_tokens` (SHA-256 of the token only, cascades with the user). A stdlib `smtplib` sender reads `SMTP_*` and `MAIL_FROM` and sends after the response; Mailpit is the mailbox in Compose. Registration sends a 24-hour link. `POST /users/me/verification` resends (3 per 15 minutes) and `POST /email-verification` takes the token. | Backend tests cover single use, expiry, a failed send not failing registration, other accounts staying unchanged and a 422 never echoing the token. |
| S7-02 · Password recovery (P7) | `POST /password-recovery` always answers 202 with the same body and emails only verified addresses, limited to 3 per email and 10 per address in 15 minutes. `POST /password-reset` spends the 30-minute token in one atomic `UPDATE … RETURNING`, sets a new Argon2 hash, cancels the account’s other reset links and returns the email. | Tests cover two concurrent resets with one winner, old JWTs getting 401, identical answers for unknown, unverified and real emails, and no password in a 422 or 429. |
| S7-03 · Account access UI | `/forgot-password`, `/reset-password` and `/verify-email` from design screen 19, the Verify banner with a 60-second resend countdown, and a “Reset your password” link in the sign-in limit alert. Links carry the token in the fragment (`#token=`); the page clears it from the address bar and sends no `Referer`. After a reset the app signs in with the new password. | The browser demo reads the mail from a test SMTP catcher. |
| S7-04 · Deletion recheck | Deletion now also removes the account’s per-account and per-email rate-limit counters, so a new account with the same email starts fresh. | A test sweeps every column that points at `users` and checks Jin’s posts, counts, activity and the moderation log after Maya is deleted. |

Two changes from the plan:

- The hosted app sends no email this sprint. SES needs an IAM task role on the API, which the release deliberately refuses, and the task can reach only port 443. Without `SMTP_HOST` the API logs that a link was issued and sends nothing. Hosted email moved to the hosting decision.
- The Playwright suite uses a small stdlib SMTP catcher in `frontend/scripts/test-backend.py` instead of Mailpit, so it needs no Docker.

## Hosted demo

Run on the hosted preview on 21 December 2026 with two disposable accounts. No email goes out from the hosted app, so the verification and reset links themselves were exercised only in the browser and backend tests.

1. `/forgot-password`, `/reset-password` and `/verify-email` load.
2. Maya registers. Your account shows the Verify banner, and Send link answers 202.
3. A recovery request for Maya’s email and for an unknown email get byte-identical 202 answers.
4. A made-up verification link and a made-up reset link both say “This link has expired or was already used.”
5. Maya likes and comments on Jin’s post. Six sign-ins with a wrong password on Maya’s email end in a 429.
6. Maya deletes her account. Jin’s post shows 0 likes and 0 comments. A new account with Maya’s email signs in at once, because deletion cleared the sign-in counter.

All accounts were then deleted, and signing in with each failed. A first attempt crashed in the demo script and left two test accounts it could no longer sign in to; they were removed with an approved one-off ECS task. Run the [browser tests](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Sprint 7 demo|sign-ins are paused"` from `frontend/`.

## Backend and release notes

The [account access notes](../backend/docs/account-access.md) record the PostgreSQL 18 exercise. With 50 requests spending one token together, the atomic `UPDATE … RETURNING` let exactly 1 through in every trial; reading first and updating afterwards let 33–50 through (mean 47.8). Spending a token takes 1.28 ms (median). With an SMTP server that waits a second, recovery for a verified email took 5.1 ms (median) and for an unknown email 4.3 ms, with one distinct body across 200 requests.

Migration 0010 adds `users.email_verified_at` and `account_tokens`. It downgrades cleanly on SQLite and Postgres.

[The first `sprint/7` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50734808935) deployed `124be44` to the backend and the frontend. The GitHub environment `threadnest` now allows only `sprint/7`. The only AWS actions were the demo cleanup task above. AWS costs were not reviewed for this summary.

Carried over:

- **Hosted email.** Needs a sender the API can reach without a task role, or a reviewed change to that rule, plus a verified sending identity.
- **`GATEWAY_SECRET` on the hosted app**, for the per-address limits.
- **The hosting and budget decision**, needed before photos in Sprint 9.

Next is Sprint 8: private accounts (P11).
