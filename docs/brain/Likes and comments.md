---
tags: [threadnest, backend, feature]
---
# Likes and comments

- **Writes are safe to repeat.** `insert_once()` uses `ON CONFLICT DO NOTHING`, so two racing likes add one row. Comments carry a `client_id`, so a retry finds the first one.
- **Activity is part of the same transaction.** `notify()` runs only when a row was really added, and undoing removes the entry. See [Activity](Activity.md).
- A post deleted mid-request surfaces as an `IntegrityError`. Turn it into a 404.
- Comments are one level, oldest first, 1 to 1,000 characters.
- Closing comments (`comments_open`) stops new comments and edits. Authors can still delete theirs.
- Nobody can comment on a draft or hidden post, not even its author (409).
- Members remove their own likes and comments on posts they can't see any more through `backend/app/routers/history.py`.

Comments load oldest first, so the UI keeps a comment you just sent under the list until its page loads.

The UI updates likes optimistically and restores the old state on failure.

Code: `backend/app/routers/comments.py`, `backend/app/routers/posts.py`, `frontend/src/components/comments.tsx`. Related: [Visibility rules](Visibility%20rules.md), [Feeds and pagination](Feeds%20and%20pagination.md).
