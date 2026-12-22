# Feed page contract (Sprint 2, S2-01)

This is the contract S2-02 and S2-03 built. The tests in
`backend/tests/test_feed_pages.py` describe it:

- `MemberFeedPageTests`: S2-02, `GET /posts` only.
- `OwnerPageTests`: S2-03, `GET /posts/mine`, including cursor reuse across
  lists, which needs an owner page.

Both are built, and no `expectedFailure` marks remain.

## Request

`GET /posts` and `GET /posts/mine` always return a page (since Sprint 3):

| Parameter | Rule |
| --- | --- |
| `limit` | Integer 1–50. Default 20. Anything else returns 422. |
| `cursor` | The `next_cursor` from the previous page. Omit for the first page. A malformed cursor returns 422. Editing a cursor can only move the position, never widen what is visible (see Privacy). |
| `published` | `/posts/mine` only, unchanged. |

Every request still needs a signed-in member (401 otherwise).

## Response

```json
{ "items": [ /* PostResponse, newest first */ ], "next_cursor": "opaque string or null" }
```

`/posts/mine` pages also return `published_total` and `draft_total`: the
member's complete counts, whichever `published` filter is used (S2-03).

- **Order:** `created_at` descending, then `id` descending. The ID breaks ties
  between posts with the same timestamp.
- **End of list:** `next_cursor` is `null`.
- **Cursor:** an opaque position (the last item's `created_at` at full
  microsecond precision, and its `id`). It
  carries no user, filter or permission.
- **Privacy:** ownership and visibility filters run before the cursor and the
  limit. A cursor reused by another account, or on another list, only moves
  through what that account may already see. Drafts never appear in the
  member feed.
- **Stability:** a post created after page 1 doesn't shift later pages,
  because later pages start strictly after the cursor's position. It appears on
  page 1 after a refresh. Publishing a draft for the first time sets its
  `created_at` to that moment, so it enters at the top. `ever_published`
  (migration `0013`) remembers this: moving a post to drafts and publishing it
  again keeps its date, so nobody can bump an old post.

## Rollout

1. Backend first (S2-02/S2-03). The array response stays the default, so the
   current frontend keeps working.
2. Move every first-party reader (the Next.js gateway and SWR views, and the
   smoke tests) to `paged=true` (S2-04). Done for the Home, Your posts,
   Drafts and Account views. The browser test that checks a draft stays out of
   another member's list still reads the array.
3. Then make pages the default and remove the unbounded array reads. Done in
   Sprint 3: no list endpoint returns an array any more.
4. Remove the `paged` parameter. Done in Sprint 4: like any unknown query
   parameter, it is now ignored.

Posts get their `created_at` from the app, in UTC with microseconds. SQLite's
`now()` keeps only whole seconds, and a cursor compared as text against those
values skipped or repeated posts.

## Test fixture

`FeedFixture` creates 60 published posts and 25 drafts:

- alice: 45 published, 23 drafts (the S2-03 acceptance case)
- bobby: 10 published, 2 drafts
- 5 legacy published posts with no author

Every three posts share one `created_at`, and the groups are 0.123457 s apart
(so a cursor that rounds to seconds or milliseconds skips posts), and the authors are interleaved, so
ID order differs from author order. Timestamps fall as IDs rise, so ordering by
ID alone gives the wrong feed, as it can on Postgres where a transaction's
`now()` doesn't follow ID order. Ties fall across both default page
boundaries, so ordering by `created_at` alone fails too. A fixture test keeps
both true. The member feed pages as
20, 20, 20 (and 7 × 8 + 4 with `limit=7`), alice's published posts as 20, 20, 5,
her drafts as 20, 3, and her unfiltered list (the account page) as 20, 20, 20, 8. The sprint demo's 20, 20, 5 member feed is the same
contract with 45 posts.

## Sprint 3 interaction counts

For each page, `with_counts` groups likes by post ID and computes both the total
and the viewer’s like state. A second query groups comments by post ID. Each
query only considers posts on the visible page. Counting separately avoids
multiplying the rows when one post has several likes and several comments.
Posts with no interactions start at zero.

Stored counters would save aggregation work for popular posts, but each insert,
retry, removal and cascading deletion would have to keep the totals in sync.
The viewer’s like state would still require a lookup. Grouped counts keep the
interaction rows as the source of truth. The tradeoff is that database work
grows with interactions on the selected posts even though the query count stays
fixed. Revisit counters if measured read latency warrants the extra writes.

`FeedQueryTests` verifies six statements for a populated page (Sprint 9 added one for photos). PostgreSQL tests
race two likes and two retries of the same comment, checking for one row in
each case. Migration tests upgrade existing posts and check for empty interaction
tables and open comments.

## Sprint 4 Following feed

A follow is one row with two foreign keys to the same table:

```text
users.id <── follows.follower_id   (who follows)
users.id <── follows.followed_id   (who is followed)
             PRIMARY KEY (follower_id, followed_id)
             CHECK (follower_id <> followed_id)
```

Both keys cascade on delete. The primary key orders rows by `follower_id`
first, so "who does X follow" (`/users/X/following` and the feed) is a range
scan of the key. "Who follows X" (`/users/X/followers`) needs
`ix_follows_followed_id`; without it, every follower list reads the whole
table.

`GET /posts/following` runs one joined query before the page:

```sql
SELECT posts.* FROM posts
JOIN follows ON follows.followed_id = posts.author_id
WHERE follows.follower_id = :me AND posts.published IS true
  -- page_of adds the cursor condition here
ORDER BY posts.created_at DESC, posts.id DESC
LIMIT 21
```

SQLite's plan for it (the test database, recorded 20 December 2026):

```text
SEARCH follows USING COVERING INDEX sqlite_autoindex_follows_1 (follower_id=?)
SEARCH posts USING INDEX ix_posts_author_id (author_id=?)
USE TEMP B-TREE FOR ORDER BY
```

It reads only the reader's follows, then each followed author's posts, and
sorts those. The sort grows with the followed authors' post count, not the
whole table.

**PostgreSQL 18 on 10,000 posts** (recorded 20 December 2026 in a
throwaway database on the local Docker server, since dropped). The dataset had
200 members, each with 50 posts one minute apart, of which 1 in 10 was a draft
(9,000 published). Each member followed 20 others (4,000 follows). Times are
warm-cache `EXPLAIN ANALYZE` runs for the first page, which fetches 21 rows.

| Query | Plan | Time |
| --- | --- | --- |
| Following feed, page 1 | Index-only scan of `pk_follows` (20 rows), hash join to a sequential scan of `posts`, top-N sort of 900 rows | 1.26 ms |
| Following feed, a later page (cursor 600 rows in) | Same, with the cursor filter in the scan (360 rows sorted) | 0.88 ms |
| Following feed, sequential scans turned off | Nested loop over `ix_posts_author_id`, 20 lookups | 0.65 ms |
| Same, with a `posts (author_id, created_at, id)` index added | PostgreSQL still chose the sequential scan | 1.14 ms |
| Followers of one member | Bitmap scan of `ix_follows_followed_id` | 0.06 ms |
| Followers, with `ix_follows_followed_id` dropped | Sequential scan of all 4,000 follows | 0.13 ms |
| Following of one member | Bitmap scan of `pk_follows` | 0.06 ms |

At this size the whole `posts` table is 93 cached pages, so a sequential scan
is as cheap as any index and the extra composite index buys nothing. No
index was added. The followers index matters more as `follows` grows: without
it, every followers page reads the whole table. Revisit the feed index when
the first page takes more than a few milliseconds.

**Why the filters come before the page.** `LIMIT` and the cursor must see
only rows the reader may read. If the query paged all posts and then dropped
drafts and unfollowed authors in Python, a page of 20 could come back with 3
posts, or none while more exist. `next_cursor` would also point at a post the
reader can't see. On the dataset above, member u100's followed authors had
none of the 21 newest posts, so paging first would have returned an empty
page even though 900 matching posts exist. `FollowingFeedTests` interleaves Maya's drafts with other
members' posts and checks that page one is still full and that both pages
together hold exactly Maya's 25 published posts.

## Sprint 5 Activity

Each Activity entry is a stored row, written in the same transaction as the
follow, like or comment that caused it:

```text
activities: id, recipient_id → users, actor_id → users, kind,
            post_id → posts (nullable), comment_id → comments (nullable),
            created_at, read_at (null while unread)
            INDEX (recipient_id, created_at, id)   -- the page and its cursor
            INDEX (post_id), INDEX (comment_id)    -- cascades and undoing a like
```

`GET /users/me/activity` runs one query for the page, with the actor, post and
comment joined in, and one more for Follow back:

```sql
SELECT ... FROM activities a
LEFT JOIN posts p ON p.id = a.post_id
JOIN users u ON u.id = a.actor_id
LEFT JOIN comments c ON c.id = a.comment_id
WHERE a.recipient_id = :me AND (a.post_id IS NULL OR p.published IS true)
  -- page_of adds the cursor condition here
ORDER BY a.created_at DESC, a.id DESC
LIMIT 21
```

**PostgreSQL 18 on 10,000 posts** (recorded 20 December 2026 in a throwaway
`postgres:18-bookworm` container, since removed). Same members, posts and
follows as the Sprint 4 dataset, plus 5 likes and 2 comments on every
published post: 67,000 Activity entries, 3,781 unread. Member u100 has 335
entries; their 5 newest posts were moved to drafts, which hides 35 entries,
including all 21 unread ones. Times are warm-cache `EXPLAIN ANALYZE` runs.

| Query | Plan | Time |
| --- | --- | --- |
| Activity page 1 (stored) | Backward scan of `ix_activities_recipient_id_created_at_id`, 56 rows read, 35 hidden rows filtered, then key lookups for post, actor and comment | 0.08 ms |
| Activity, a later page (cursor 200 in) | Same scan starting at the cursor, 21 rows read | 0.06 ms |
| Built on the fly (follows ∪ likes ∪ comments on my posts) | Three index scans appended, all 300 matching events sorted, then joins | 4.2 ms |
| Unread count, paging index only | Bitmap scan of all 335 of the member's entries, 314 read ones filtered | 0.14 ms |
| Unread count, partial index `(recipient_id) WHERE read_at IS NULL` | Bitmap scan of the 21 unread entries only | 0.04 ms |
| Remove one actor's 335 entries (account deletion cascade) | Sequential scan of all 67,000 entries | 2.4 ms |
| Same, with an index on `actor_id` | Bitmap index scan | 0.6 ms |
| Unfollow's lookup (kind, actor, recipient) | Paging index on `recipient_id`, 335 rows, 334 filtered | 0.47 ms |

**Stored versus on the fly.** The stored table is about 50 times faster for a
page because the index already holds the order: it reads a page's worth of
rows and stops. The on-the-fly version has to collect and sort every
follower, like and comment the member ever received before it can cut the
first 21, so its cost grows with the member's whole history. It would also
need a separate read-state table keyed by three different kinds of source
row. The price of storing is a second write on each follow, like and comment,
and code to remove the entry on undo; the cascades cover the deletes.

**Paging index versus a partial unread index.** The partial index is 3.5
times faster for the badge count and tiny (48 kB against 4.9 MB for the
paging index), because it holds only unread rows. Both are well under a
millisecond here. No index was added: the count is polled once a minute per
open tab, and the paging index already serves it. Add the partial index when
a member's history reaches the tens of thousands of entries, since the count
then reads all of them.

**No `actor_id` index.** Deleting an account removes the member's entries as
an actor with a sequential scan (2.4 ms on 67,000 rows). That grows with the
whole table, but account deletion is rare. Add the index if it passes about
50 ms.

**Why the filter comes before the page.** For u100, all 21 of the newest
entries are on posts that were moved to drafts. Paging first and dropping
hidden entries afterwards would return an empty first page while 300 visible
entries exist, and `next_cursor` would point at a hidden entry. The unread
count has the same trap: u100 has 21 unread rows but 0 visible ones, so
counting before the filter would show a badge for nothing. Both queries use
the same `visible()` filter in `routers/activity.py`.
`ActivityApiTests` drafts the 20 newest of 25 liked posts and checks that the
first page still holds the other 5, and that pages of 1 and 20 cost the same
number of queries.

## Baseline before pagination (recorded 19 December 2026)

Measured on the fixture with SQLite in tests. `FeedQueryTests` now checks
that a page takes 5 statements (the grouped like and comment counts were added
in Sprint 3; Sprint 9's grouped photo query makes it 6) and sends 20 posts, however many likes or comments they have.
Comments use the same cursor, oldest first (`page_of(..., newest_first=False)`).

| Measure | Before pagination |
| --- | --- |
| SQL statements for `GET /posts` | 3: the auth user lookup, one posts query, one batched author load (no N+1) |
| Posts per response | All published posts (60). It grows with every post. |
| Response size, 60 short posts | 10,271 bytes |
| Response size, 60 posts at the 120/2,000-character limits | 136,651 bytes (about 2.3 KB a post) |

With 20-item pages, a full page of maximum-length posts is about 45 KB, no
matter how many posts exist.
