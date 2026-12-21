# Sprint 8 review

Sprint 8 delivered all four items in the [sprint plan](product/sprints.md#sprint-8--private-accounts). Members can make their account private. Their posts then reach only followers they approve. Everyone else sees the name, picture and counts, and a direct link to a post returns not found. Following a private account sends a request, which the owner approves or declines from Activity. The owner can also remove a follower. Going public approves every pending request.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S8-01 · Privacy setting and follow requests | Migration 0011 adds `users.is_private` and a `follow_requests` table, and allows the `follow_request` Activity kind. `follow()` locks the owner’s row, so a request and a switch to public can’t cross. Approving deletes the request first, and only the caller whose delete removed it adds the follow. New routes: `PUT /users/me/privacy`, `PUT`/`DELETE /users/me/follow-requests/{username}` and `DELETE /users/me/followers/{username}`. | Backend tests cover requests, approve, decline, remove, cancel and going public. On PostgreSQL, concurrent approvals of one request add one follow. |
| S8-02 · One visibility rule | `readable_by(viewer)` is a single SQL expression: the post is listed and its author is the viewer, public or followed. It filters the Home feed, `/posts/latest`, profile posts, single posts (404), comments, likes, counts and history titles. A private profile’s posts and Followers and Following lists return 403 to members who aren’t approved. | Tests walk every transition (public → private, request, approve, decline, remove, private → public), drafts, operators and the Following feed. |
| S8-03 · Private account UI | “Who can see your posts” on Your account, Follow / Requested / Following buttons, a locked profile with a Private badge, Approve and Decline in Activity, and Remove on your own Followers list. | The three-account browser demo passes, and screenshots were checked against the design. |
| S8-04 · Deletion and operators | Deleting either side removes its requests and their Activity. Operators still open any published post by ID, private ones included, and see nothing else from private accounts. | The deletion sweep covers `follow_requests` with requests in both directions. |

One change from the plan: the first version of the visibility rule used two `EXISTS` checks and made the Home feed about 6 times slower. The backend exercise replaced it with one `IN` (see below).

## Hosted demo

Run on the hosted preview on 21 December 2026 with three disposable accounts: an owner, a follower from before the switch, and a stranger.

1. The follower follows the owner, and the owner goes private.
2. The stranger sees the profile marked private with 1 follower. The profile posts and the Followers list return 403, and a direct link to the owner’s post returns 404. The existing follower still opens it.
3. The stranger’s follow becomes a request, and the owner’s Activity shows it. After the owner approves, the stranger opens the post. Approving again changes nothing.
4. The owner removes the old follower, who then gets 404. The follower asks again and the owner declines; still 404, and no request is left.
5. The follower asks once more and the owner goes public. The request becomes a follow, and the post opens.
6. The profile, Your account and Activity pages load.

All three accounts were then deleted, and signing in with each failed. A first run stopped early because the script misread a response shape, and its cleanup deleted the three accounts it had made. Run the [browser demo](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Sprint 8 demo"` from `frontend/`.

## Backend and release notes

The [private accounts notes](../backend/docs/private-accounts.md) record the PostgreSQL 18 exercise on 10,000 posts and 1,000 follows. Five forms of the rule returned the same first page. The shipped `IN` over public and followed authors takes 2.03 ms (median) with 25% private authors and 1.17 ms with 90%, against 1.56 ms with no filter. The first version took 9.88 ms. No index was added.

Migration 0011 downgrades cleanly on SQLite and Postgres. A threaded token test that was flaky on SQLite moved to the PostgreSQL suite.

[The first `sprint/8` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50771636089) deployed `c9a6f6a`. The first backend attempt rolled back after the deployment alarm fired: a scanner sent 48 requests to paths that don’t exist during the rollout. The new tasks were healthy and the logs had no 5xx. Rerunning the failed jobs deployed the backend and the frontend. The GitHub environment `threadnest` now allows only `sprint/8`. The only other AWS actions were read-only checks of the stack events, alarms and logs. AWS costs were not reviewed for this summary.

Carried over:

- **Hosted email.** Needs a sender the API can reach without a task role, or a reviewed change to that rule, plus a verified sending identity.
- **`GATEWAY_SECRET` on the hosted app**, for the per-address limits.
- **The deployment alarm counts 404s from scanners**, so a burst of them during a rollout rolls the release back.
- **The hosting and budget decision**, needed before photos in Sprint 9.

Next is Sprint 9: photos in posts.
