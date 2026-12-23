---
tags: [threadnest, backend, security]
---
# Visibility rules

The most important rules in the project. They live in `backend/app/routers/posts.py`.

> [!danger] Never filter on `Post.published` alone
> For what other members may see, use `readable_by(viewer)`.

| Building block | Meaning |
| --- | --- |
| `Post.listed` | Published and not hidden by an operator |
| `readable_by(viewer)` | Listed, and the author is the viewer, public, followed by the viewer, or missing (legacy) |
| `visible_post()` | One post by ID: your own, readable, or any published post if you are an operator. Otherwise 404. |
| `require_author()` | 403 unless you wrote it |
| `require_access()` in `backend/app/routers/users.py` | 403 on a private account's posts and follower lists |

## Who gets what

| Viewer | Draft | Hidden by operator | Private author, not approved |
| --- | --- | --- | --- |
| Author | Yes | Yes, marked | n/a |
| Member | 404 | 404 | 404 |
| Operator | 404 | Yes, by ID | Yes, by ID, never in feeds |
| Guest | 401 | 401 | 401 |

A post you can't see is a **404, not a 403**, so its existence isn't revealed.

## Things that follow from this

- `with_counts()` hands out signed photo links. Only pass it posts the viewer may read. See [Photos](Photos.md).
- The Following feed uses `Post.listed` with a join on `follows`, which is safe only because a follow is always approved. See [Follows and private accounts](Follows%20and%20private%20accounts.md).
- Unpublishing or hiding a post also hides its likes, comments and [Activity](Activity.md). Republishing brings back what remains.
- Private history (`backend/app/routers/history.py`) lets members remove their own likes and comments on posts they can no longer see, without showing the title.
- Responses never include an email or a draft that isn't yours.
- Visibility filters run before the cursor and limit, so pages stay full. See [Feeds and pagination](Feeds%20and%20pagination.md).

More: `backend/docs/private-accounts.md`.
