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
  page 1 after a refresh. Publishing a draft keeps its original `created_at`, so
  it takes its original place in the feed, not the top. Whether publishing
  should move a post to the top is a product decision for S2-04.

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

`FeedQueryTests` verifies five statements for a populated page. PostgreSQL tests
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

## Baseline before pagination (recorded 19 December 2026)

Measured on the fixture with SQLite in tests. `FeedQueryTests` now checks
that a page takes 5 statements (the grouped like and comment counts were added
in Sprint 3) and sends 20 posts, however many likes or comments they have.
Comments use the same cursor, oldest first (`page_of(..., newest_first=False)`).

| Measure | Before pagination |
| --- | --- |
| SQL statements for `GET /posts` | 3: the auth user lookup, one posts query, one batched author load (no N+1) |
| Posts per response | All published posts (60). It grows with every post. |
| Response size, 60 short posts | 10,271 bytes |
| Response size, 60 posts at the 120/2,000-character limits | 136,651 bytes (about 2.3 KB a post) |

With 20-item pages, a full page of maximum-length posts is about 45 KB, no
matter how many posts exist.
