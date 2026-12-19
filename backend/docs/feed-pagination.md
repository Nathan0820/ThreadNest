# Feed page contract (Sprint 2, S2-01)

This is the contract S2-02 and S2-03 build. The tests in
`backend/tests/test_feed_pages.py` describe it. Tests for behaviour that isn't
built yet are marked `expectedFailure`. Remove each mark when its feature
lands. An unexpected pass fails the suite, so a mark can't be forgotten.

## Request

`GET /posts` and `GET /posts/mine` opt in with `paged=true`:

| Parameter | Rule |
| --- | --- |
| `paged` | `true` returns a page. Absent keeps today's array response. |
| `limit` | Integer 1–50. Default 20. Anything else returns 422. |
| `cursor` | The `next_cursor` from the previous page. Omit for the first page. A malformed or tampered cursor returns 422. |
| `published` | `/posts/mine` only, unchanged. |

Every request still needs a signed-in member (401 otherwise).

## Response

```json
{ "items": [ /* PostResponse, newest first */ ], "next_cursor": "opaque string or null" }
```

- **Order:** `created_at` descending, then `id` descending. The ID breaks ties
  between posts with the same timestamp.
- **End of list:** `next_cursor` is `null`.
- **Cursor:** an opaque position (the last item's `created_at` and `id`). It
  carries no user, filter or permission.
- **Privacy:** ownership and visibility filters run before the cursor and the
  limit. A cursor reused by another account, or on another list, only moves
  through what that account may already see. Drafts never appear in the
  member feed.
- **Stability:** a post published after page 1 doesn't shift later pages,
  because later pages start strictly after the cursor's position. It appears on
  page 1 after a refresh.

## Rollout

1. Backend first (S2-02/S2-03). The array response stays the default, so the
   current frontend keeps working.
2. Move every first-party reader (the Next.js gateway and SWR views, and the
   smoke tests) to `paged=true` (S2-04).
3. Then make pages the default and remove the unbounded array reads.

## Test fixture

`FeedFixture` creates 45 published posts and 25 drafts:

- alice: 30 published, 23 drafts
- bobby: 10 published, 2 drafts
- 5 legacy published posts with no author

Every three posts share one `created_at`, and the authors are interleaved, so
ID order differs from author order. The member feed pages as 20, 20, 5, and
alice's drafts as 20, 3.

## Baseline before pagination (recorded 19 December 2026)

Measured on the fixture with SQLite in tests. `FeedBaselineTests` checks the
query count.

| Measure | Today |
| --- | --- |
| SQL statements for `GET /posts` | 3: the auth user lookup, one posts query, one batched author load (no N+1) |
| Posts per response | All published posts (45). It grows with every post. |
| Response size, 45 short posts | 7,397 bytes |
| Response size, 45 posts at the 120/2,000-character limits | 102,187 bytes (about 2.3 KB a post) |

With 20-item pages, a full page of maximum-length posts is about 45 KB, no
matter how many posts exist.
