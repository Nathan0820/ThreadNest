# Sprint 8 private accounts

Notes from the Sprint 8 backend exercise: how to express "the author is public,
is me, or is someone I follow" in SQL so that every list stays one cheap query.

## The rule

`readable_by(viewer)` in `app/routers/posts.py` is the one filter for posts in
other members' lists:

```sql
posts.published AND posts.hidden_at IS NULL AND (
  posts.author_id IS NULL OR posts.author_id = :viewer
  OR posts.author_id IN (
    SELECT id FROM users WHERE is_private = false
    UNION ALL
    SELECT followed_id FROM follows WHERE follower_id = :viewer))
```

It is a plain SQL expression, so the Home feed, `/posts/latest`, a single post
(`visible_post()`, including its `FOR UPDATE` form) and history titles all use
it unchanged. The Following feed doesn't need it: a `follows` row is already an
approved follow, so it keeps its join on `follows`.

## Five ways to write it

**PostgreSQL 18** (recorded 21 December 2026 in a throwaway
`postgres:18-bookworm` container on a laptop, since removed). 500 members,
10,000 posts (5% drafts, 2% hidden), 1,000 follows, and a viewer who follows
50 members. The query is the Home feed's first page (20 rows plus one to detect
the next page). Each time is the median of 200 `EXPLAIN ANALYZE` runs. Every
form returned the same first page.

| Form | 25% private: reads 7,330 posts | 90% private: reads 1,816 posts |
| --- | ---: | ---: |
| No privacy filter (Sprint 7, for reference) | 1.56 ms | 1.53 ms |
| **One `IN` over public and followed authors (shipped)** | **2.03 ms** | **1.17 ms** |
| `LEFT JOIN` users and follows, filter after | 3.14 ms | 2.36 ms |
| `UNION` of three post queries, then sort | 5.25 ms | 3.10 ms |
| `NOT EXISTS` private author `OR EXISTS` follow (first version) | 9.88 ms | 9.68 ms |
| One correlated `EXISTS` on users with a nested follow check | 10.37 ms | 9.60 ms |

Every form scans `posts` and keeps the 21 newest with a top-N sort, as the
Sprint 4 notes found for the unfiltered feed. They differ in what each of the
10,000 rows costs:

- The `IN` form builds one hash of allowed author IDs (public members plus the
  50 followed) and probes it once per post. With most authors private it is
  faster than no filter, because fewer rows reach the sort.
- The join forms hash `users` and `follows` and join every post to both before
  filtering, which costs about 1 ms more.
- The `UNION` form sorts and de-duplicates every readable post before the limit.
- The first version, two `EXISTS` checks inside one `OR`, was about 6 times
  slower than no filter. Postgres turned both into hashed subplans, and each
  alone costs about 1 ms on this data (0.91 and 1.14 ms counting all posts).
  Together they cost 9.4 ms. The plans don't show why, and this wasn't
  investigated further. The `IN` form avoids it.

The Following feed, unchanged, takes 1.23 ms (hash join of the viewer's 51
follows to `posts`).

## Indexes

No index was added. All five forms read the whole `posts` table at this size,
and the subqueries use `pk_follows` (follower first) and the `users` primary
key. The Sprint 4 note still applies: revisit a `posts (created_at, id)` index
when sequential scans of `posts` stop being cheap.

## Checks

- The backend suite (two-account checks at every privacy transition) passes
  with both versions of `readable_by()`.
- `visible_post(lock=True)` was run on Postgres with the `IN` form: the owner
  and an approved follower get the post with a row lock, a stranger gets 404.
