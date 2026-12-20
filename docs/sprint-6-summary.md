# Sprint 6 review

Sprint 6 delivered all three items in the [sprint plan](product/sprints.md#sprint-6--limits-and-operator-controls). Repeated sign-in attempts and bursts of writes are now limited with a clear retry time, and a designated operator can hide and un-hide any post, with every decision recorded.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S6-01 · Rate limits (P6) | Counts live in a Postgres `rate_limits` table (migration 0008), one atomic upsert per attempt. Sign-in: 5 attempts per email in 15 minutes, cleared by a successful sign-in, and 20 per browser address. Sign-up: 5 per address per hour. Writes: 60 per account per minute. Over a limit the API returns 429 with `Retry-After`, and the app says “Please try again in N minutes.” | Backend tests cover each limit, recovery after the window and that a 429 never echoes the password. A PostgreSQL test starts 10 attempts at once against a limit of 3 and gets exactly 3 through. A browser test shows the message. |
| S6-02 · Operator hide and un-hide | `users.is_operator`, set only by `scripts/set_operator.py`. `PUT /posts/{id}/hidden` with a reason; members get 403. Hidden posts leave feeds, profiles, counts, comments and Activity through one `Post.listed` rule; the author sees them marked. Each change writes one `moderation_actions` row in the same transaction (migration 0009). | Backend tests cover visibility everywhere, permissions, repeats writing nothing, drafts staying private from operators and audit rows outliving the post. |
| S6-03 · Operator UI | Hide post / Un-hide post in the post menu with a required reason, and a `/moderation` log in the style of design screen 18 without the reports queue. Members get the not-found page. | The browser demo runs the whole flow with a member, an author and an operator. |

One change from the plan: hiding and un-hiding is a single `PUT` with `hidden: true|false` instead of a `PUT` and a `DELETE`, matching how comments are closed.

## Three-member demo

Run on the hosted preview on 21 December 2026 with three disposable accounts. Omar was made an operator with a one-off ECS task (`python -m scripts.set_operator`), approved for this demo.

1. Six sign-ins with a wrong password on an unused email: five 401s, then a 429 and “Too many attempts. Please try again in 15 minutes.”
2. Jin posts “Cheap followers”. Maya, a member, has no menu on it, gets 403 from the hide API and a not-found page at `/moderation`.
3. Omar hides the post with the reason “Selling followers”. For Maya the post returns 404, it is gone from her feed and Jin’s profile count drops to 0. Jin still sees it, marked “Hidden by an operator”.
4. Omar un-hides it and Maya can open it again. The moderation log lists the un-hide, then the hide, each with Omar’s name and reason.

All three accounts were then deleted, and signing in with each failed. The two audit rows stay in the database with the post and operator removed, as designed. Run the [browser tests](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Sprint 6 demo|sign-ins are paused"` from `frontend/`.

## Backend and release notes

The [limits and operator notes](../backend/docs/limits-and-operators.md) record the PostgreSQL 18 exercise. With 50 attempts started together and a limit of 10, the atomic upsert let 10 through every time; reading the count first and writing it afterwards let all 50 through. Per-process memory counters on two API tasks let twice the limit through. An upsert takes 1.5 ms (median), almost all of it the commit. Adding `hidden_at IS NULL` to the feed filter cost nothing measurable (1.20 ms against 1.22 ms on 10,000 posts).

Migration 0008 adds `rate_limits`; 0009 adds `users.is_operator`, `posts.hidden_at` and `moderation_actions`. Both downgrade cleanly on SQLite and Postgres.

[The first `sprint/6` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50647775569) deployed `253603d` to the backend and the frontend. The GitHub environment `threadnest` now allows only `sprint/6`. The only AWS action was the one-off operator task for the demo. AWS costs were not reviewed for this summary.

Carried over:

- **`GATEWAY_SECRET` on the hosted app.** Without it the per-address sign-in and sign-up limits are skipped there; the per-email and per-account limits work. Setting it needs a secret on both Amplify and ECS, so it was deferred to the hosting decision.
- **The hosting and budget decision**, needed before photos in Sprint 9.

Next is Sprint 7: email verification and password recovery (P7).
