# Sprint 5 review

Sprint 5 delivered all three items in the [sprint plan](product/sprints.md#sprint-5--activity). Members now have a private Activity page that shows new followers and other people’s likes and comments on their posts, with an unread badge.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S5-01 · Record activity (P5) | Each follow, like and comment adds an entry in the same transaction. Repeats, retries and self-actions add none. Unfollowing, unliking and deleting the comment, post or account remove it. Migration 0007 backfills existing actions as read. | Backend tests cover repeats, undo and cascades. A PostgreSQL test sends two likes at once and gets one entry. A migration test backfills existing data. |
| S5-02 · Activity API and page | `/activity` follows design screen 16: New and Earlier, unread tint and dot, Follow back, comment quotes, the empty state and the side panel. Opening an entry marks only that one read. Entries on drafted posts are hidden and come back on republish. | Backend tests cover privacy (another member’s entry is a 404), hidden posts before the page limit and a fixed query count per page. The browser demo opens a comment and a profile. |
| S5-03 · Unread badge and Mark all as read | An unread pill in the side nav and on the phone tab bar, where Activity replaces Drafts. It refreshes on focus, every minute and after reading, and clears on sign-out. Mark all as read is safe to repeat. | A browser test checks the badge after a reload, that another member never sees it, Mark all as read, the phone tab and sign-out. |

The sprint also moved releases to `sprint/5` (#57) and recorded the roadmap agreed on 20 December 2026: a slimmed Sprint 6, a hosting decision, then account recovery, private accounts, photos and short videos (#56).

## Two-member demo

Run on the hosted preview on 20 December 2026 with two disposable accounts, Jin and Maya.

1. Maya follows Jin, likes his post “Weekend plans” and comments on it.
2. Jin’s side nav says Activity 3, and the page shows 3 new entries.
3. Jin opens the comment, which goes to the post, and Maya’s follow, which goes to her profile.
4. After a reload Jin has 1 unread entry, the like, and the badge says 1. Maya, who did the acting, has no badge.
5. Maya unlikes the post and Jin moves it to drafts. The like and comment entries disappear, only the follow is left and the badge is gone.

Both accounts were then deleted, and signing in with either one failed. Run the [browser tests](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Activity"` from `frontend/`.

## Backend and release notes

Activity is a stored `activities` table: recipient, actor, kind, optional post and comment, `created_at` and a nullable `read_at`, with every foreign key cascading. A page reads the `(recipient_id, created_at, id)` index and stops after 21 rows, then joins the actor, post and comment. The [Activity notes](../backend/docs/feed-pagination.md#sprint-5-activity) record PostgreSQL 18 plans on 10,000 posts and 67,000 entries: a page takes 0.08 ms, against 4.2 ms when built on the fly from follows, likes and comments. A partial unread index made the badge count 3.5 times faster (0.04 ms against 0.14 ms), but the count is already well under a millisecond at this size, so no index was added. The list and the count share one visibility filter that runs before the limit. Without it, a member whose newest posts were drafted would see an empty page and a badge for entries they can’t open.

Migration 0007 adds the table and backfills existing follows, likes and comments as already read. Downgrading drops all Activity.

[The first `sprint/5` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50635046656) deployed `107804d` to the backend and the frontend. The GitHub environment `threadnest` now allows only `sprint/5`, and the integration ruleset protects `sprint/5`. No AWS change was needed. AWS costs were not reviewed for this summary.

Sprint 6 will add rate limits on sign-in and writes, and an operator who can hide posts with an audit log. Reports and mute were dropped from P6. Before media (Sprints 9 and 10), the hosting and budget decision has to be made, since the AWS free tier is ending.
