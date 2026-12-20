# Sprint 4 review

Sprint 4 delivered all three items in the [sprint plan](product/sprints.md#sprint-4--followers-following-and-profiles). Members can now see who wrote a post, follow them and read a feed of only the people they follow.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S4-01 · Read-only profiles (P9) | Author names open `/people/{username}` with the username, counts and published posts, 20 at a time. Drafts and email never appear. Legacy posts without an author have no link. | Backend tests check that drafts and email are absent for every reader. A browser test opens a profile from a post. |
| S4-02 · Follow and unfollow | Follow, Follow back and Following buttons, follower and following counts, and both lists, paged. One row per direction; following yourself is rejected. | Concurrent follows leave one row on PostgreSQL. Deleting an account removes its follows in both directions. |
| S4-03 · Following feed (P10) | Home has Everyone and Following tabs. Following shows only followed members' published posts, with a "You follow N people" panel and an empty state. | Three-account backend and browser tests cover paging, unpublishing, unfollowing, the empty state and sign-out. |

The sprint also removed the Sprint 2 `paged=true` shortcut, widened profiles to the design's 760px column, gave the landing page a living hero scene and a circular theme reveal (#48) and moved releases to `sprint/4` (#49).

## Two-member demo

Run on the hosted preview on 20 December 2026 with two disposable accounts, Jin and Maya.

1. Jin follows Maya. Jin's Following list is [Maya]. Maya's Followers list is [Jin], marked "Follows you". Maya's post appears in Jin's Following feed.
2. Maya follows Jin back.
3. Jin unfollows Maya. Jin's button now says Follow back.
4. Only Maya's follow remains: Jin has 1 follower and follows no one, and Maya has no followers and follows 1 person. Jin's Following feed is empty again.

Both accounts were then deleted, and signing in with either one failed. Run the [browser test](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Sprint 4 demo"` from `frontend/`.

## Backend and release notes

A follow is one row with two foreign keys to `users`, both cascading. The `(follower_id, followed_id)` primary key serves "who does X follow" and the Following feed; `ix_follows_followed_id` serves "who follows X". The [Following feed notes](../backend/docs/feed-pagination.md#sprint-4-following-feed) record PostgreSQL plans on 10,000 posts: the feed's first page takes about 1.3 ms, and an extra posts index went unused, so none was added. Privacy filters run before the cursor and limit, so a page is never short because of rows the reader can't see.

Migration 0006 adds the `follows` table and leaves existing data unchanged. Downgrading drops every follow. API clients that still send `paged=true` keep working: the parameter is now ignored like any unknown one.

[The first `sprint/4` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50612792335) deployed `91091bf` to the backend and the frontend. The GitHub environment `threadnest` now allows only `sprint/4`, and the integration ruleset protects `sprint/4`. No AWS change was needed. AWS costs were not reviewed for this summary.

Sprint 5 will add Activity, a private inbox of new followers, likes and comments. The pilot still needs the privacy, support and budget decisions in the [product requirements](product/PRD.md#scope-boundaries-and-decisions).
