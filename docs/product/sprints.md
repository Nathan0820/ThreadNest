# Threadnest sprint plan

[Product requirements](PRD.md) · Draft 0.2 · 19 December 2026

**Recommendation** — finish Sprint 1, then make feed reads predictable in Sprint 2. Ship likes and comments in Sprint 3, then connect people through profiles, followers and a Following feed in Sprint 4.

Sprint numbers express order. Duration, available hours and team velocity are open. Plan one working feature at a time, measure actual effort in Sprint 2 and split later sprints if needed. The developer owns delivery and verification. Name a pilot organizer and moderation contact before onboarding participants.

## Close Sprint 1

- [x] Both jobs in [the release after PR #10](https://github.com/Nathan0820/ThreadNest/actions/runs/50433866329) deployed successfully. The preview reported revision `e7ff306`. A disposable account test verified cancellation, wrong-password rejection, successful deletion, second-session invalidation and rejection of a subsequent login.
- [x] AWS confirmed the email subscription and both CloudWatch alarms reported `OK`. See the [operations guide](../../infra/aws/operations.md).
- [ ] If no controlled draft existed before this deployment, schedule a before-and-after check for the next one. Record only the test ID and outcome.
- [ ] Review Sprint 1 against the [audit](../../infra/aws/sprint-1-audit.md). Merge the tested `sprint/1` branch into `main` through a PR. Create `sprint/2` from updated `main` and extend required checks to that branch.

**Release decision.** CI already covers `sprint/**`. The current release jobs, artifact uploads, stale-commit checks, release scripts, environment and AWS trust are tied to Sprint 1. A green Sprint 2 build alone will not update the preview. Proposed policy for this short-lived demo is one active sprint branch at a time. Confirm that policy before changing permissions.

The release PR must review [the workflow](../../.github/workflows/ci.yml), [environment setup](../../scripts/configure_cd.py), [OIDC trust](../../infra/aws/cd-trust.json), [backend release](../../scripts/release_aws.py) and [frontend release](../../scripts/release_frontend.py) together. Keep release concurrency and stale-commit checks aligned. Test that PRs, stale revisions and other branches cannot deploy. Reuse the demo only while the budget permits. Do not grant all sprint branches release access.

## Sprint 2 · Read larger feeds without losing your place

**Demo** — With 45 published posts and private drafts, a reader loads 20, then 20, then 5 posts. A newly published post appears after refresh. A failed page request leaves the first page intact. The author sees accurate totals and a second account sees no drafts.

| Order | Work item | Completion test | Depends on |
| --- | --- | --- | --- |
| S2-01 | Specify the page contract and create deterministic fixtures. Include tied timestamps, two authors, drafts and legacy posts without owners. | A failing test describes the first page, cursor, final page, invalid input and private scope. Record current query and payload sizes. | Sprint branch ready |
| S2-02 | Add bounded authenticated feed reads in FastAPI and forward the cursor through Next.js. Use the existing descending creation time and ID order. | Traverse every original published post ID exactly once despite an intervening insert. Invalid cursors fail clearly. Default 20, maximum 50. | S2-01 |
| S2-03 | Page owner-only lists and return separate published and draft totals. | A member with 45 published posts and 23 drafts sees both complete totals. A different account cannot reuse a cursor to see them. | S2-02 |
| S2-04 | Add Load more, retry, end-of-list and refresh to all three views. Reconcile cached pages after edits, publication, deletion and sign-out. | Run the demo on desktop and mobile. Back navigation preserves loaded items. Switching accounts exposes no previous private data. | S2-02, S2-03 |
| S2-05 | Apply P2 validation and audience labels to create and edit. | API and browser agree on trimmed blank input, exact limits, over-limit text and emoji. Invalid edits preserve the original post. | Independent |
| S2-06 | Prepare the release handoff described above and test against disposable data. | Verify the intended SHA, readiness, draft persistence and rollback instructions. Record actual hours and carryover. | Policy decision, S2-01 through S2-05 for release |

**Proposed contract.** Add an opt-in page response containing `items` and `next_cursor`. A null cursor ends the list. Preserve existing array responses during the backend-first rollout so the old frontend continues working. Move all first-party readers and smoke tests before retiring the old contract. Apply ownership and visibility filters before the cursor and limit. A cursor conveys position only. Record the plan for removing unbounded reads.

**Backend exercise.** Compare PostgreSQL query plans on a disposable dataset of 10,000 posts before and after any proposed index. Explain the tie-breaker, measure page size and database calls, and check whether adding an index helps both member feed and owner queries. Keep benchmark data out of the hosted demo.

**If capacity is tight**, ship member feed pagination and validation first. Keep existing owner lists and totals working together until both can migrate. Move unfinished items to the next planning review and keep P1 open.

### Close Sprint 2 (release handoff, S2-06)

- [x] S2-01 to S2-05 merged into `sprint/2` through PRs #16 to #20. Each passed CI, including PostgreSQL and browser tests, and a Sonnet review.
- [x] [The release of `8f2caa2`](https://github.com/Nathan0820/ThreadNest/actions/runs/50466866745) deployed the backend and the preview successfully. The preview health check returned `ok` with revision `8f2caa266180ddc6104d899a9bb09936787b3ba9`, the head of `sprint/2`.
- [x] Disposable account test on the preview, 19 December 2026: 17 of 17 checks passed. A draft stayed listed after reload and after signing out and in, with totals of 0 published and 1 draft. A second account got 404 for it, and it was absent from that account's drafts and from the member feed. Both accounts and their posts were deleted, and their sign-ins then failed.
- [x] Rollback: Sprint 2 adds no migration. `created_at` now comes from the app, which needs no schema change, so the previous API task ARN can be restored as described in [continuous deployment](../../infra/aws/continuous-deployment.md#failure-and-rollback). The previous web deployment can be restored through Amplify, as described in [frontend deployment](../../infra/aws/frontend-deployment.md).
- [x] Actual hours: 9, on 19 December 2026.
- [x] Sprint 2 demo on the preview, 19 December 2026, run with Playwright in desktop Chrome and an emulated Pixel 7. With two throwaway accounts, all checks passed on both. All 45 published posts appeared once, in order, 20 at a time, and no drafts appeared. The author saw pages of 20, 20 and 5, 3 drafts, and totals of 45 and 3. An offline Load more kept page 1 and Try again recovered. Back navigation kept loaded pages. A new post appeared at the top after refresh (desktop only). Both accounts were then deleted and their sign-ins failed. Not yet tried by hand on a real phone.

**Carryover to the next planning review**

- The PostgreSQL backend exercise: compare query plans on 10,000 disposable posts before and after any index.
- [x] Rollout step 3 in the [feed page contract](../../backend/docs/feed-pagination.md): make pages the default and remove the unbounded array reads. Done at the start of Sprint 3; the `paged` parameter was removed in Sprint 4.
- After signing out and in on the same tab, Home refetches the previous number of pages once. No data leaks (deferred in PR #19).
- Rare control characters that Python and JavaScript trim differently, such as U+001F and U+FEFF (noted in PR #20).
- The two open Sprint 1 items above.

## Sprint 3 · Likes and comments

[Sprint 3 review](../sprint-3-summary.md)

**Demo** — Jin likes Maya’s post from Home and opens the post to comment. Maya sees one like and one comment. Jin edits the comment, unlikes the post and sees the same totals after reloading.

| Order | Work item | Completion test |
| --- | --- | --- |
| S3-01 | Add post likes and viewer state (P8). Enforce a unique member and post pair in PostgreSQL. Use explicit like and unlike operations. | Two concurrent likes add one row. Repeating unlike leaves zero. Verify counts from a second account and deny guest access. |
| S3-02 | Show accessible like controls and totals in feeds and detail. | Counts stay consistent after navigation. A failed request restores the old state. Loading 20 posts avoids a separate query per post. |
| S3-03 | Add one level of comments, totals and author controls (P3–P4). | Only members can read. Members can add, edit and remove their own comments. Test duplicate submission, pagination, closing and reopening comments, and denied edits by a second account. |
| S3-04 | Handle hidden and deleted content across both features. | Unpublish, remove an interaction through private history and republish. Only surviving interactions reappear. Delete the post or account and verify related records and counts. |

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the two-member demo and tests failed likes and unlikes, ownership, pagination and hidden posts. Run the demo on its own with `npm run test:e2e -- -g "Sprint 3 demo"` from `frontend/`.

**Backend exercise.** The [feed query notes](../../backend/docs/feed-pagination.md#sprint-3-interaction-counts) compare grouped counts with stored counters. The [PostgreSQL suite](../../backend/tests/test_postgres_migrations.py) checks concurrent writes and runs the [migration tests](../../backend/tests/test_migrations.py) against existing posts with no interactions.

## Sprint 4 · Followers, following and profiles

**Demo** — Jin follows Maya. Jin’s Following list contains Maya and Maya’s Followers list contains Jin. Maya follows Jin back. Jin unfollows Maya. Only Maya’s follow remains.

| Order | Work item | Completion test |
| --- | --- | --- |
| S4-01 | Link author names to read-only profiles (P9). | Signed-in members see the username, counts and paginated published posts. Drafts and email stay private. Legacy posts without an author have no profile link. |
| S4-02 | Add follow and unfollow controls, counts and both paginated lists. | Enforce a unique directed pair and reject self-follows. Concurrent retries leave correct totals. Verify both sides after account deletion. |
| S4-03 | Add the Following feed beside Home (P10). | With three accounts, show the followed author’s published posts only. Verify empty state, pagination, unfollow, unpublish and sign-out. Home requires sign-in. |

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the two-member demo and the three-account Following feed test. The demo also passed on the hosted preview on 20 December 2026 ([Sprint 4 review](../sprint-4-summary.md)). Run it on its own with `npm run test:e2e -- -g "Sprint 4 demo"` from `frontend/`.

**Backend exercise.** The [Following feed notes](../../backend/docs/feed-pagination.md#sprint-4-following-feed) draw both foreign keys from a follow to users, compare the indexes for each list and inspect the joined feed query with PostgreSQL timings on 10,000 posts.

## Sprint 5 · Activity

[Sprint 5 review](../sprint-5-summary.md)

**Demo** — Maya follows Jin, likes Jin’s post and comments on it. Jin sees 3 unread items, opens the comment and Maya’s profile, and still has 1 unread after reloading. Maya unlikes the post and Jin unpublishes it, and those entries disappear from Jin’s Activity.

| Order | Work item | Completion test |
| --- | --- | --- |
| S5-01 | Record activity (P5) in the same transaction as each follow, like and comment. Undoing the action or deleting the comment removes the entry. Acting on your own post creates nothing. Migration `0007` backfills existing follows, likes and comments as already read. | Repeated and concurrent actions leave one entry. Deleting the post or either account removes its entries. Migrations pass on fresh and existing data. |
| S5-02 | Add the private Activity API and the `/activity` page (design screen 16), paged 20 at a time, with unread markers, Follow back, comment quotes, the empty state and the side panel. Opening an item marks only that item read. | Another account can’t read or change your activity. Entries on unpublished posts are hidden and return on republish. A page costs a fixed number of queries. |
| S5-03 | Show the unread count in the desktop side nav and as the phone Activity tab, which replaces Drafts. Add Mark all as read. | Marking all is safe to repeat. The count refreshes on focus and every 60 seconds, survives reloading, clears on sign-out and is never shown to another account. |

**Storage decision.** Store each entry in an `activities` table with the recipient, actor, kind, optional post and comment, `created_at` and a nullable `read_at`. Foreign keys cascade, so deleting a post, comment or account removes its entries. The alternative is to build the list on the fly from follows, likes and comments with a separate read-state table. That avoids writing twice, but every page has to merge three sources and read state has no single row to live on.

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the Sprint 5 demo and the unread badge test (reloads, privacy, Mark all as read, the phone tab and sign-out). The demo also passed on the hosted preview on 20 December 2026 ([Sprint 5 review](../sprint-5-summary.md)). Run them with `npm run test:e2e -- -g "Activity"` from `frontend/`.

**Backend exercise.** The [Activity notes](../../backend/docs/feed-pagination.md#sprint-5-activity) compare the stored table with building the list on the fly (0.08 ms against 4.2 ms for a page on 10,000 posts), compare the paging index with a partial unread index for the badge, and show why the visibility filter runs before the page limit.

Carried over: the hosting and budget decision.

## Sprint 6 · Limits and operator controls

[Sprint 6 review](../sprint-6-summary.md)

**Demo** — A client keeps failing to sign in as Maya, gets a 429 with a retry time, and signs in after waiting. Jin posts too fast and is told when he can post again. Omar, an operator, hides Jin’s post with a reason, and it disappears from every feed, profile and Activity list. Maya can’t hide posts. Omar’s audit log shows who hid the post, when and why. When Omar un-hides it, it comes back.

| Order | Work item | Completion test |
| --- | --- | --- |
| S6-01 | Add rate limits (P6). Counters live in a Postgres `rate_limits` table and are updated with one atomic upsert per request (migration `0008`). Sign-in is limited per email and per client address. Writes (posts, comments, likes, follows) are limited per account. Going over the limit returns 429 with `Retry-After`, and the UI says when to try again. Keep the existing Argon2 concurrency cap. | Concurrent requests can’t go past the limit. The limit resets after the window. One person’s failures can’t lock others out beyond the per-email cap. A 429 never echoes the password. |
| S6-02 | Let operators hide and un-hide posts. Add `users.is_operator`, set only by a `backend/scripts/set_operator.py` task. Add `posts.hidden_at` and a `moderation_actions` audit table (operator, post, action, reason, time). Add `PUT` and `DELETE /posts/{id}/hidden`, both requiring a reason. Hidden posts drop out through the existing visibility filters, and the author sees a “hidden by an operator” notice. | A member gets 403. Each hide and un-hide writes one audit row in the same transaction. Feeds, profiles, counts and Activity all leave out hidden posts. |
| S6-03 | Add the operator UI. Operators see Hide or Un-hide in the post menu, which opens a reason dialog. Add a `/moderation` audit log page, adapted from design screen 18 without the reports queue. | Members never see the controls, and the page returns 404 for them. The e2e demo passes. |

**Client address decision.** FastAPI sees only the Next.js gateway’s address. The gateway will forward the client address in a header signed with a shared secret, and the backend will trust it only when the signature checks out. If that turns out too costly, the fallback is to limit sign-in by email only. The limits themselves (planned at 5 failed sign-ins per 15 minutes and 30 writes a minute) are set in S6-01.

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the Sprint 6 demo and the sign-in limit test. The demo also passed on the hosted preview on 21 December 2026 ([Sprint 6 review](../sprint-6-summary.md)). Run them with `npm run test:e2e -- -g "Sprint 6 demo|sign-ins are paused"` from `frontend/`.

**Backend exercise.** The [limits and operator notes](../../backend/docs/limits-and-operators.md) compare an atomic upsert with read-then-write and per-process counters under 50 concurrent attempts, and measure the cost of filtering hidden posts.

Carried over: `GATEWAY_SECRET` on the hosted app (per-address limits), and the hosting and budget decision, needed before Sprint 9.

## Sprint 7 · Account access

[Sprint 7 review](../sprint-7-summary.md)

**Demo** — Maya registers and gets a verification email in the test mailbox. Until she opens the link, a “Verify your email” banner stays up. She can still sign in. Later she forgets her password, asks for a recovery link, and sets a new password from the email. Her session on another device stops working. Opening the same link a second time fails, and so does an expired one. A recovery request for an unknown or unverified email gets the same answer as a real one, and no email goes out. Jin’s account doesn’t change at any point.

| Order | Work item | Completion test |
| --- | --- | --- |
| S7-01 | Add email delivery and verification. Migration `0010` adds `users.email_verified_at` and an `account_tokens` table (user, purpose `verify` or `reset`, SHA-256 hash of the token, `expires_at`, `used_at`). It cascades when the user is deleted. Existing accounts start unverified. A small stdlib `smtplib` sender reads `SMTP_*` and `MAIL_FROM`. Mailpit is the mailbox in Compose and Playwright. Registration sends a verification link that lasts 24 hours. Add `POST /users/me/verification` (resend, rate-limited) and `POST /email-verification`, which takes the token. | Only the hash is stored. A token works once and fails after it expires. A failed send doesn’t fail registration. Verifying one account leaves every other account unchanged. |
| S7-02 | Add password recovery (P7). `POST /password-recovery` always returns the same 202 with the same timing. It emails only verified addresses and is rate-limited per email and per client address through `rate_limits`. `POST /password-reset` takes the token and a new password (12 characters minimum) and uses up the token in one atomic `UPDATE … WHERE used_at IS NULL AND expires_at > now() RETURNING`. Links last 30 minutes. A reset sets a new Argon2 hash, so the `account` binding ends every old session. It also cancels the account’s other open reset tokens. Add both routes to the 422 handler’s password-scrub set. | Two concurrent resets with one token: exactly one wins. Old JWTs get 401. Unknown, unverified and real emails get the same response. A 422 or 429 never echoes the password. |
| S7-03 | Add the account access UI from design screen 19: `/forgot-password`, `/reset-password`, `/verify-email`, the Verify banner with a resend countdown, and the rate-limit alert. Links carry the token in the URL fragment (`#token=`), so it stays out of server logs and the `Referer` header. Add gateway routes that follow the usual pattern. | The e2e demo passes, reading the mail from Mailpit. A reused or expired link shows a clear message and offers a new one. Signing in clears the SWR cache. |
| S7-04 | Recheck account deletion across follows, likes, comments, activity, rate-limit rows, moderation records and the new tokens. | Deleting Maya removes her rows and leaves Jin’s posts, counts and activity correct. The tests cover each table. |

**Delivery decision.** Use one SMTP sender everywhere. Mailpit catches mail locally and in e2e. The hosted app will use Amazon SES in sandbox mode, which can send only to verified test inboxes. That is enough for the demo and costs nothing at this volume. Setting up SES (identity, SMTP credentials as a secret, the ECS task environment) changes real AWS resources, so it waits for approval at sprint close. If a send fails, the error is logged without the token and the response doesn’t change.

**Verification decision.** Verification doesn’t block sign-in. Unverified members see a banner, and recovery works only for verified addresses (P7). Blocking sign-in would lock out existing accounts, and the demo doesn’t need it.

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the Sprint 7 demo, reading the mail from a test SMTP catcher, and the sign-in limit test with its reset link. A demo without email also passed on the hosted preview on 21 December 2026 ([Sprint 7 review](../sprint-7-summary.md)). Run them with `npm run test:e2e -- -g "Sprint 7 demo|sign-ins are paused"` from `frontend/`.

**Backend exercise.** The [account access notes](../../backend/docs/account-access.md) compare an atomic `UPDATE … RETURNING` with read-then-update under 50 concurrent uses of one link, measure whether recovery timing reveals accounts, and explain why a reset needs no session table.

Carried over: hosted email (no SES this sprint, see the review), `GATEWAY_SECRET` on the hosted app, and the hosting and budget decision, needed before Sprint 9.

## Sprint 8 · Private accounts

[Sprint 8 review](../sprint-8-summary.md)

**Demo** — Maya makes her account private. Jin already follows her, so he keeps seeing her posts. Omar taps Follow and it becomes Requested; Maya sees his request in Activity. Until she approves, Omar sees only her name, picture and counts: no posts, no likes or comments on them, no follower lists, and a direct link to her post is not found. Maya approves Omar and her posts appear in his feeds. She then removes Jin as a follower, and her posts disappear for him. When Maya goes public again, every pending request is approved.

| Order | Work item | Completion test |
| --- | --- | --- |
| S8-01 | Add the privacy setting and follow requests. Migration `0011` adds `users.is_private` (default false) and a `follow_requests` table (requester, owner, `created_at`, unique pair, cascades with either user), and allows a `follow_request` Activity kind. `PUT /users/me/privacy` switches the setting; going public turns every pending request into a follow. `PUT /users/{username}/follow` on a private account creates a request instead of a follow, and `DELETE` cancels either. `PUT` and `DELETE /users/me/follow-requests/{username}` approve or decline. `DELETE /users/me/followers/{username}` removes a follower. The profile response adds `is_private` and `requested_by_me`. | Following a private account never creates a `follows` row. Approving moves the request into `follows` once, even when repeated or raced. Existing followers stay when an account goes private. Only the owner can approve, decline or remove. |
| S8-02 | Apply one per-viewer visibility rule. A post is visible to a viewer when it is listed and its author is public, is the viewer, or is followed by the viewer. Use it everywhere `Post.listed` decides what other members see: Home and Following feeds, `/posts/latest`, profile posts, a single post (404, not 403), comments, likes, counts, Activity and history titles. A private profile shows name, picture and counts to members who aren’t approved, and its Followers and Following lists return 403. | Two-account checks cover every transition: public → private, request, approve, decline, remove follower, private → public. A member who isn’t approved gets nothing from any list, count detail, comment or direct link. Queries stay one grouped query per list. |
| S8-03 | Add the private account UI. A “Private account” switch on Your account with a short explanation, Follow / Requested / Following button states, a locked profile (“This account is private. Follow to see their posts.”), follow requests in Activity with Approve and Decline, and Remove on the owner’s Followers list. Adapt design screens 04, 14, 15 and 16; there is no screen for these states yet. | The e2e demo passes with three accounts. Signing out and in as another member never shows the previous member’s private data. |
| S8-04 | Recheck account deletion and operators. Deleting either side removes requests and their Activity. Operators keep opening published posts by ID for moderation, including private ones, and see no other private content. | Deletion tests cover `follow_requests`. An operator test checks a private post opens by ID and stays out of the operator’s feeds. |

**Request decision.** Pending requests live in their own table, so `follows` keeps meaning “approved follower”. Follower counts, the Following feed and connection lists then need no change, and a forgotten filter can’t leak posts to someone who only asked. Existing followers are kept when an account goes private, as on Threads and Instagram; Remove follower covers the case where the owner wants someone gone.

**Visibility decision.** P11 shows members who aren’t approved a private profile’s name and counts only, so its Followers and Following lists are hidden from them too. Likes and comments that someone left before an account went private stay in place, and that member can still remove them through their history, which no longer shows the post’s title. Accounts stay members-only either way (P1).

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the three-account Sprint 8 demo. The demo also passed on the hosted preview on 21 December 2026 ([Sprint 8 review](../sprint-8-summary.md)). Run it with `npm run test:e2e -- -g "Sprint 8 demo"` from `frontend/`.

**Backend exercise.** The [private accounts notes](../../backend/docs/private-accounts.md) compare five forms of “author is public, the viewer or followed” on 10,000 posts and 1,000 follows. The shipped `IN` over public and followed authors takes 2.03 ms against 9.88 ms for the first version, and no index was added.

Carried over: hosted email, `GATEWAY_SECRET` on the hosted app, the deployment alarm counting scanner 404s (see the review), and the hosting and budget decision, needed before Sprint 9.

## Sprint 9 · Photos

[Sprint 9 review](../sprint-9-summary.md)

**Demo** — Jin picks two photos for a post, one taken on a phone with its location in the file. The composer shows both, he removes one and adds another, and publishes. Maya sees the photos in Home and on the post, and the copy she downloads carries no location or camera data. A guest gets nothing, and a photo link copied more than five minutes ago no longer opens. Jin makes his account private: Omar, who isn’t approved, gets no photo links at all. Jin moves the post to drafts and the photos disappear for Maya; he deletes it and the files are removed from storage.

| Order | Work item | Completion test |
| --- | --- | --- |
| S9-01 | Add photo storage and uploads. Migration `0012` adds `post_photos` (random `id`, `owner_id` and nullable `post_id` that cascade, `position`, `width`, `height`, `created_at`). A small storage module has an S3 backend (boto3, also used with MinIO in Compose) and a local-folder backend for tests. `POST /photos` takes one image (JPEG, PNG or WebP, 10 MB at most, 6,000 px per side at most), applies the EXIF orientation, re-encodes it as a JPEG of at most 2,048 px on the long side with no metadata, stores it under a random key and returns the photo without a post. Unattached photos older than a day are deleted the next time their owner uploads. | Only re-encoded JPEGs reach storage, with no EXIF, GPS or ICC text. Wrong types, oversized files, image bombs and truncated files get 413, 415 or 422 and store nothing. A failed upload to storage leaves no row. |
| S9-02 | Attach and serve photos. Creating or editing a post takes `photo_ids` (up to 4, owned by the author and not attached elsewhere, kept in the given order). Post responses carry `photos` with `width`, `height` and a signed link that lasts 5 minutes, issued only when the viewer may read the post under the Sprint 8 rule. Drafts, hidden and unreadable posts issue no links. Deleting a post or an account deletes its files after the transaction commits; a failure is logged and the next sweep retries. | Two-account checks: a follower, a member who isn’t approved, a guest, a draft, an operator-hidden post and an expired link. Feeds stay one grouped query per page for photos. Deleting a post or an account leaves no object in storage. |
| S9-03 | Add photos to the UI. The composer gets an Add photos button (up to 4), resizes each image in the browser before upload, and shows previews with Remove and an upload state. Post cards and the post page show a 1–4 photo grid that keeps its shape while loading, with alt text from the post title. A gateway route forwards uploads with `readBytes` and its own size cap. Adapt design screens 05 and 07; there is no screen for photos yet. | The e2e demo passes with three accounts. A failed upload shows a clear message and leaves the draft intact. Signing out and in as another member shows no previous member’s photos. |
| S9-04 | Add the AWS pieces and the budget, as templates and scripts. A private S3 bucket (all public access blocked, encryption, TLS only, no listing for the app) and an API task role that can only read, write and delete objects under `posts/` in that bucket. The release script accepts only that role instead of none, and a guard rule checks both. An AWS Budgets alert at the agreed monthly amount. Applying them to the real account waits for approval at sprint close. | cfn-lint and the guard rules pass. Release tests reject any other task role and any wider policy. The runbook lists the new monthly costs. |

**Storage decision.** Photos live in a private S3 bucket and reach the browser through short-lived signed links, not through the API. Videos in Sprint 12 will use the same path, and the API never streams large files. This needs an API task role, which the release has refused until now; the new role can touch only `posts/` in one bucket. MinIO stands in for S3 in Compose, and a local folder in unit and browser tests.

**Photo decision.** Up to 4 photos per post. Unpublishing or hiding a post stops new links for its photos, and republishing brings them back. Deleting the post or the account deletes the files. A signed link already handed out keeps working until it expires, at most 5 minutes later.

**Hosting decision.** Stay on the current AWS setup and add S3. Record a monthly budget with an AWS Budgets alert, with the amount chosen at sprint close. Alerts arrive late and stop nothing, so the runbook keeps the shutdown steps.

**Verification.** The [browser suite](../../frontend/tests/threadnest.spec.ts) includes the three-account Sprint 9 demo. A two-account check of uploads, links, privacy and deletion passed on the hosted site on 22 December 2026 ([Sprint 9 review](../sprint-9-summary.md)).

**Backend exercise.** The [photo upload notes](../../backend/docs/photo-uploads.md) measure uploads at the hosted 512 MB. One encoder thread and an 8-megapixel limit for PNG and WebP keep the API alive where the first version was killed. Signed links use 12 ms of API CPU per page against 140 ms for streaming.

Carried over: tight API memory and the hosting cost, both to check before Sprint 10, hosted email, `GATEWAY_SECRET` on the hosted app, and the deployment alarm counting scanner 404s.

## Sprint 10 · One server

[Sprint 10 review](../sprint-10-summary.md)

**Demo** — The site moves to one small server while its web address, accounts, posts and photos stay the same. Maya signs in with her old password and finds her posts and photos. A release with a broken health check rolls itself back. Last night’s backup restores into an empty database with the same row counts.

| Order | Work item | Completion test |
| --- | --- | --- |
| S10-01 | Describe the server. A new template adds one `t4g.small` (2 GB, ARM) to the existing ECS cluster, with a fixed address, a separate encrypted data disk that outlives the server, and a private backup bucket. Only ports 80 and 443 are open. There is no SSH; access is through Session Manager. Three ECS services run on it: the API, PostgreSQL 18 and Caddy for HTTPS. CI builds and tests the image on an ARM runner. | cfn-lint and Guard pass. New guard rules reject an open database port, SSH, an unencrypted disk, and any role wider than its job. The stack is built locally at the planned memory limits, and the upload test from Sprint 9 still passes in it. |
| S10-02 | Release to it and look after it. `release_aws.py` runs migrations and updates the API on the server, keeping its checks on the image, the commit and the photo role. ECS rolls back a version that doesn’t become healthy. A nightly job writes a database dump to the backup bucket and keeps 14 days. Alarms cover a failed or missing backup, a full disk and an unhealthy server. | Release tests cover a failed migration, an unhealthy version and a wrong image type. A dump restores into an empty PostgreSQL with matching row counts and roles. |
| S10-03 | Move. Rehearse with a copy of the data while the old setup keeps serving. Then stop writes, copy the database, compare row counts, point the website at the new address and run the hosted check. Remove the old load balancer, API and database only after seven good days. | The rehearsal records how long the copy takes. After the move, an existing account signs in, an old photo opens, and a new post and photo work. The first full week’s cost is compared with the estimate. |

Videos were planned as the second half of this sprint. On 22 December 2026 they moved out, so the move closes as its own piece of work. They are now [Sprint 12](#sprint-12--short-videos).

**Hosting decision.** One server replaces the load balancer, Fargate and RDS, which make up most of the bill. It stays on ECS, so the task roles, secrets, image registry, logs and most of the release script are kept. Photos stay in S3 and the website stays on Amplify. Lightsail is cheaper, but it would need a permanent AWS key to reach the photos. Leaving AWS is cheaper still, but keeps the API at 512 MB and is the largest move.

| Monthly cost, Singapore, 22 December 2026 | USD |
| --- | ---: |
| `t4g.small` at 0.0212/hour | 15.48 |
| Disks: 30 GB system and 10 GB data at 0.096/GB | 3.84 |
| One public IPv4 address at 0.005/hour | 3.65 |
| Four secrets at 0.40 | 1.60 |
| **Estimated total** | **about 25** |

This leaves out taxes, Amplify, logs, image storage, backup storage and traffic. The setup it replaces is estimated at USD 65–80.

**HTTPS decision.** Only the website’s server calls the API, so the API needs no name of its own. Caddy gets a free Let’s Encrypt certificate for the fixed IP address. These last about six days, so renewal must work unattended: S10-02 adds an alarm before one expires. If the rehearsal shows this isn’t dependable, use a domain name instead.

**What gets worse.**

- One machine holds everything. If it fails, the site is down until it is replaced, and up to a day of writes can be lost if its data disk fails too.
- The API stops for a short time during each release, because one server can’t run two copies on the same port.
- System and PostgreSQL updates become our job. The runbook gets a monthly step.
- Containers on one server are less separated than on Fargate. They can’t use the server’s own role, and the database accepts connections only from inside the server.

**Going back.** Until the website points at the new address, nothing has changed for members. After that, going back loses anything written since the move, so the hosted check runs before writes reopen. The old database is kept stopped for the seven days (AWS restarts a stopped database after seven), then deleted with a final snapshot.

**Timing.** The move goes live as soon as S10-03 is ready instead of waiting for the sprint to close, because each day on the old setup costs more. Releases switch to `sprint/10` at that point.

**Backend exercise.** Measure the API, PostgreSQL and Caddy together in 2 GB: memory at rest, during 12 large uploads with sign-ins, and during a backup. Use the result to set each container’s limit.

Carried over: hosted email, `GATEWAY_SECRET` on the hosted app, and the deployment alarm counting scanner 404s, which goes away with the load balancer.

## Sprint 11 · Pilot and review

> **Not done.** The project closed on 23 December 2026. This is the plan as it stood, written for the AWS setup.

**Demo** — Five testers who know one another join, post, comment and follow for seven days. The review shows the result for each of the five [pilot targets](PRD.md#how-we-decide-whether-to-continue), the largest obstacle seen, and what to build next.

| Order | Work item | Completion test |
| --- | --- | --- |
| S11-01 | Agree the terms. Choose the testers, the start and end dates, who handles moderation, how long operator records are kept, and a hosting budget. Write a short welcome note that says who can read posts, that any signed-in member counts, and how to delete an account. | Every point under “Before recruitment” in the PRD has an answer. Names and addresses stay out of this public repository. |
| S11-02 | Make the live site ready for real members. Send verification and recovery email, and set `GATEWAY_SECRET` for the per-address limits. | On the live site, a new account verifies its email, recovers its password once, and loses its old sessions. The link fails the second time. Too many sign-ins from one address get 429, and another address still gets in. |
| S11-03 | Count the results. One read-only script reports totals for conversations and returning members, without names, addresses or text. It leaves out demo and check accounts. | Tests with fixed data cover the edges: an author’s own comments, both sides of midnight in Asia/Kuching, and deleted posts. |
| S11-04 | Run the pilot. Watch each first session with consent, check alarms daily, and stop on any privacy or ownership failure. Then fix the largest obstacle. | The review records all five targets, errors, the week’s hosting cost and the decision on the next feature. |

**Order decision.** On 23 December 2026 the pilot moved ahead of videos. The app has no users yet, so nobody has asked for videos, and they are the costliest feature left.

**Release decision, to confirm.** Releases normally move to a new sprint branch when the sprint closes. The pilot needs S11-02 live before anyone joins, so releases would move to `sprint/11` as soon as Sprint 10 closes.

**To decide in S11-02: email.** The app is built for Amazon SES. A new SES account can send only to addresses that were verified first. Either verify each tester’s address, or ask AWS to lift that limit.

**Known gap.** Posts store when they were created, not when they were published. A draft written before the pilot and published during it counts by its creation date.

**Backend exercise.** Write the returning-members query twice, with a plain join and with a window function. Compare their plans on 10,000 posts and explain the difference.

## Sprint 12 · Short videos

> **Not done.** The project closed on 23 December 2026. This is the plan as it stood, written for the AWS setup.

**Demo** — Jin picks a short clip on a phone, sees the upload progress and publishes it. Maya plays it in Home and on the post, and the copy she downloads carries no location. A clip that is too long, too large or not a playable MP4 is refused with a clear message, and Jin’s draft stays intact. Jin makes his account private, and Omar, who isn’t approved, gets no video link. Jin deletes the post and the file leaves storage.

| Order | Work item | Completion test |
| --- | --- | --- |
| S12-01 | Try real phones, then add uploads. First record clips on an iPhone and an Android phone, and note the container, codecs, size and location data that reach a web page. Migration `0014` adds `post_videos` (random `id`, `owner_id` and nullable unique `post_id` that cascade, `width`, `height`, `duration_ms`, `size`, `created_at`). `POST /videos/uploads` returns a signed form for one MP4 of at most 50 MB at `posts/incoming/{user}/{id}`, valid for 5 minutes. `POST /videos/{id}` checks the uploaded file and copies it to `posts/{id}.mp4`. A new limit covers uploads per member. The local-folder store gets the same two steps. | The phone results are written down before the checks are built. Wrong types, broken or oversized index data, clips over 60 seconds, codecs outside the allowed list and clips with location data get 422 and store nothing. Another member can’t complete someone’s upload. Replacing the file during or after the check never changes the stored video. Completing twice gives one row. |
| S12-02 | Attach and serve videos. Creating or editing a post takes `video_id` (owned by the author, not attached elsewhere, and not together with photos). Post responses carry `video` with its size, duration and a 5-minute signed link, issued only by `with_counts()`. Deleting a post or an account deletes the file after the commit, and unclaimed videos are swept as photos are. | Two-account checks: a follower, a member who isn’t approved, a guest, a draft, an operator-hidden post and an expired link. Ten posts claiming one video at once give one winner. Feeds use one more grouped query per page. Deleting a post or an account leaves no object under `posts/`. |
| S12-03 | Add videos to the UI. The composer gets an Add video button with a progress bar and Cancel. The browser checks the length and size, and blanks location and other descriptive data, before uploading. Posts show the browser’s own player, which keeps its shape while loading, never starts by itself, and gets a new link if the old one expires while paused. There is no design screen for videos, so adapt screens 05 and 07. | The e2e demo passes with three accounts. A failed or cancelled upload leaves the draft intact. Playback resumes at the same place after a link expires. Signing in as another member shows no previous member’s video. Clips from both phones play in Chrome, Safari and Firefox. |
| S12-04 | Add the AWS pieces, as templates. The photo bucket accepts browser uploads only from the website’s address, and deletes anything under `posts/incoming/` after a day. The API’s role stays the same, because it already covers `posts/`. Applying the change to the account waits for approval, and it must be live before the video screens are released. | cfn-lint and Guard pass, and a rule rejects any other allowed address. A hosted check uploads, plays and deletes a clip with two accounts, and shows that a file over 50 MB and a changed form are refused by S3. |

**Upload decision.** The browser uploads straight to S3, so 50 MB files never pass through the website’s gateway or the 2 GB server. S3 enforces the size and the exact file name from the signed form. The API then reads only the parts of the file it needs, a few MB at most.

**Checking decision.** A signed form may be used again until it expires, so the author could swap the file after it passes. Every read during the check, and the copy that follows, therefore names the same file version (`ETag`), and no form ever allows writing to the final address. Nobody else gets a link before the copy.

**Privacy decision.** Phones write their location into videos. Photos lose it by re-encoding, but videos aren’t re-encoded. The browser blanks that data in the file’s index, and the API refuses any file that still has it. The API doesn’t trust the browser to have done it.

**Video decision.** One video per post, instead of photos. No conversion, captions, cover image or automatic play in this sprint. Members who need captions get only the post’s text, which is a known gap.

**To decide after the phone test: iPhone clips.** iPhones often save HEVC video in a `.mov` file, which not every browser plays. If the test shows web pages receive those files, choose one:

- Refuse them, and explain how to record in “Most Compatible”.
- Convert in the browser before upload, which is more work and slower on old phones.
- Convert on AWS, which adds a service, a monthly cost and a waiting state.

Converting on the server itself isn’t an option: it shares 2 CPUs and 2 GB with the database.

**Cost.** Traffic is what grows. This uses the prices in the [AWS guide](../../infra/aws/README.md).

| New monthly cost | Rate in USD | Example: 100 clips of 30 MB, each watched 20 times |
| --- | --- | ---: |
| Storage | 0.025 per GB-month | 0.08 |
| Traffic, 60 GB | 0.12 per GB after the account’s free 100 GB | 0.00, or 7.20 if the free part is used up |

Nothing caps traffic: a member can replay a clip as often as they like, and the budget email arrives late. The player loads only the start of a clip until someone presses play.

**Before starting.** The pilot review decides whether videos are still the next feature. No video code exists yet.

**Backend exercise.** Send 10 clips through the check at once, including files with an oversized index. Measure the API’s memory and CPU, and compare with streaming the same clips through the API.

## After Sprint 12

Nothing is planned after videos. The pilot review chooses what follows. If a sprint is too large, split work at a demonstrable user flow. Keep tester recruitment behind the privacy, support, recovery and budget checks. Public and private accounts both stay members-only: guests can’t read anything (P1).

## Definition of done for each sprint

1. Demonstrate the agreed user journey, empty state, failure recovery and unauthorized behavior with two accounts where applicable.
2. Test migrations on fresh and existing data when the schema changes. Check query counts and document rollback or a safe forward fix.
3. Pass backend/PostgreSQL, Docker, AWS validation and frontend/browser checks. Review changes through a feature PR such as `sprint-2/feat/feed-pagination` into `sprint/2`.
4. Record which revision is actually running, verify hosted behavior when released and note any remaining gaps. Review actual AWS usage against the agreed budget.
5. Capture one backend lesson, compare planned and completed work, and update the PRD before choosing the next sprint. Promote the finished integration branch to `main` through review.
