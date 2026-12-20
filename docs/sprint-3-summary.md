# Sprint 3 review

Sprint 3 delivered all four items in the [sprint plan](product/sprints.md#sprint-3--likes-and-comments). Members can now have a conversation on a post and control what remains visible when the post changes.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S3-01 · One like per member and post | Explicit like and unlike operations return the count and the viewer’s state. | Concurrent writes leave one row. Repeated unlikes leave none. |
| S3-02 · Consistent controls | Feed and detail views share optimistic updates. A failure restores the old count and offers a retry. | Browser tests interrupt both operations and check the result after navigation. |
| S3-03 · Comments | Members manage their own comments. Post owners can close and reopen a conversation. | Tests cover duplicate submissions, pagination and a second account attempting an edit. |
| S3-04 · Visibility and deletion | Drafts hide interactions. Members can still remove their own interactions from private history. | Republishing restores only surviving interactions. Deletion tests check related records and counts. |

The sprint also delivered the updated reading and writing screens, local recovery of unfinished posts, and a shared GitHub deployment environment named `threadnest`.

## Two-member demo

1. Maya publishes a post. Jin likes it on Home and adds a comment on the post page.
2. Maya opens the post and sees one like and one comment.
3. Jin edits the comment and removes the like. Both members reload and see the edited text, one comment and zero likes.
4. Maya selects **Only you** in the editor and sees what will happen to the conversation before saving.

Run the [browser test](../frontend/tests/threadnest.spec.ts) with `npm run test:e2e -- -g "Sprint 3 demo"` from `frontend/`.

## Backend and release notes

The feed uses separate grouped queries for likes and comments. Joining both sets of rows directly would inflate counts for posts with multiple likes and comments. The [query notes](../backend/docs/feed-pagination.md#sprint-3-interaction-counts) explain the five-statement page read and the tradeoff with stored counters.

Migrations 0004 and 0005 preserve existing posts. They start with no interactions and comments open. Downgrading drops interaction data. Preserve a database backup and prefer a forward fix once members have interacted. API clients should consume paginated post responses.

The 20 December AWS review found reported usage below the monthly learning budget. Cost Explorer marked daily amounts as estimates, and the current day was incomplete. The [release record](https://github.com/Nathan0820/ThreadNest/releases/tag/v0.3.0) tracks the hosted revision separately from the main merge commit.

Sprint 4 will focus on profiles, followers and the Following feed. The pilot still needs the privacy, support and budget decisions in the [product requirements](product/PRD.md#scope-boundaries-and-decisions).
