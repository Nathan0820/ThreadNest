---
tags: [threadnest, backend, feature]
---
# Feeds and pagination

Every list returns `{items, next_cursor}`, 20 by default and 50 at most, through `page_params` and `page_of()` in `backend/app/routers/posts.py`.

- The cursor is `created_at` plus an ID tie-breaker. A post published while you read never shifts later pages.
- A draft gets a new `created_at` the first time it is published, so it enters at the top. `ever_published` keeps that date on every later publish, so old posts can't be bumped.
- The cursor carries no permissions. Used by another account, it only moves through what that account may see.
- Apply [Visibility rules](Visibility%20rules.md) **before** `page_of()`, so pages aren't short.
- `created_at` is set in Python because SQLite's `now()` drops microseconds and breaks cursors.
- `with_counts()` adds likes, comments and photos with one grouped query each. Don't join likes and comments together: that inflates both counts.
- Load authors with `selectinload(Post.author)`.

| Feed | Route | Filter |
| --- | --- | --- |
| Home | `GET /posts` | `readable_by(viewer)` |
| Following | `GET /posts/following` | Join on `follows`, plus `Post.listed` |
| Yours | `GET /posts/mine` | Your own posts, with both totals |
| Profile | `GET /users/{username}/posts` | `require_access()`, then `Post.listed` |

On the web side, `frontend/src/lib/feeds.ts` owns the SWR keys. See [Frontend](Frontend.md).

Measurements and query plans: `backend/docs/feed-pagination.md`.
