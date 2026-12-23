# Threadnest product requirements

**Draft 0.2 · 19 December 2026 · Small-group pilot**
[Delivery plan](sprints.md) · [Sprint 1 audit](../../infra/aws/sprint-1-audit.md) · [Operations](../../infra/aws/operations.md)

## What we want to learn

Can a small group use Threadnest to start a conversation, respond to someone else and come back to it later? Building that experience should also teach the developer how to design, test and operate a relational backend.

Members can now respond to a post with likes and comments. The next challenge is finding an author again without scrolling through the entire feed.

**Proposed pilot.** Recruit 5–10 willing testers who already know one another. Start with harmless public topics such as “What did you build this week?” The group size describes recruitment. Registration is open. Anyone who signs in can read published posts, including through a shared link. Tell testers this before they join and show the audience in the composer. If they need a private group, pause recruitment and design membership controls first.

## Starting point

The [Sprint 1 release audit](../../infra/aws/sprint-1-audit.md) verified registration, sign-in, sign-out, author-only editing and deletion, private drafts and a public feed in desktop and mobile browser layouts. [PR #10](https://github.com/Nathan0820/ThreadNest/pull/10) added account deletion to the Sprint 1 branch. A [live test with a disposable account](sprints.md#close-sprint-1) verified deletion and session invalidation.

Signed-out visitors get a product tour and a local writing preview. All post APIs require authentication. Member and personal feeds load 20 posts at a time. The API returns account totals. Members can like and comment on published posts and review their own interactions in private history. Following and Activity are still planned. These are observations about the product. We have yet to interview the proposed group.

## A successful first conversation

1. Maya writes a draft on her phone. She sees that only she can read it. She returns later, sees **Members only** next to Publish and shares it.
2. Jin signs in, returns to Maya’s post, likes it and adds a comment. He can correct the comment or undo the like.
3. Jin taps Maya’s username and follows her. Maya sees Jin in **Followers**. Jin sees Maya in **Following**. Maya can follow him back independently.
4. Maya opens Activity and responds with a comment. The next day Jin opens the Following feed and finds Maya’s latest published post.
5. Maya returns the original post to drafts. Jin can no longer see it in either feed, on her profile or through Activity. Following Maya never gives him access to her drafts.

## Requirements and acceptance criteria

The **social milestone** covers P1–P4 and P8–P10 with test accounts. The **pilot** also needs P5–P7, P11 and the photos in P12. Short videos come after the pilot, if its review still wants them. Proposed limits can change after the first usability test.

| ID | User need | Acceptance criteria |
| --- | --- | --- |
| P1 | Read at my own pace | Home, Your posts and Drafts show 20 items initially, newest first. Load more preserves the current list and position. Retry keeps loaded items. A refresh shows new posts. Totals on Account count all owned items. |
| P2 | Know who can see my writing | The composer labels private drafts and members-only publishing. Both API and web reject blank posts, titles over 120 characters and bodies over 2,000 characters. Rejection preserves entered text. Unpublishing removes the post from other members’ views. |
| P3 | Comment on a post | Signed-in members can add a plain-text comment of 1–1,000 characters after trimming to a published post. Guests must sign in before reading posts or comments. Show the total on the post and comments oldest first in pages of 20. Duplicate submissions from a retry create one comment. |
| P4 | Control my comments | Only the comment author can edit or delete their comment. A post owner can close or reopen comments. Closing leaves existing comments readable and lets their authors remove them. |
| P5 | See who interacted with me | Private Activity shows new followers and other people’s likes and comments on my posts. Open the actor’s profile or relevant post. Exclude self-interactions, undone actions and unavailable targets. Reopening an item does not increase the unread count. |
| P6 | Stay safe from abuse | Repeated login and write attempts have tested limits and a clear retry path. A designated operator can hide and un-hide any post with a reason, and every decision is recorded; ordinary members cannot. (Reports and mute were dropped on 20 December 2026 to keep the project focused.) |
| P7 | Keep control of my account | Members can recover access through a verified email address, sign out and delete their account. Recovery links expire after one use or 30 minutes. Recovery invalidates old sessions. Deletion requires the current password and removes the member’s authored content. |
| P8 | Like a post | Signed-in members can like or unlike a published post from a feed or post detail. Show a members-only total and an accessible pressed state for the viewer. One like per member and post. Repeated requests cannot inflate counts. Undo a failed UI change and offer retry. |
| P9 | Follow people | Tap an author’s username to open a member profile with username, published posts and follower and following counts. Signed-in members can browse both lists in pages of 20, follow or unfollow instantly and never follow themselves. One direction does not imply the reverse. No email or drafts appear. |
| P10 | Catch up with people I follow | Signed-in readers can switch between the members-only Home feed and Following. Following shows only published posts from followed accounts, newest first, using P1 pagination. Unfollowing removes that author’s posts from Following without affecting Home. An empty feed links to Home to find authors. |
| P11 | Choose who sees my posts | A member can make their account private. Only approved followers then see their published posts, likes and comments on them, and their profile’s post list; others see the profile’s name and counts only. Following a private account sends a request that shows in the owner’s Activity. Public and private accounts are both members-only. |
| P12 | Share photos and short videos | Members can attach photos and short MP4 videos (about 60 seconds, 50 MB) to a post. Files are checked, photos are re-encoded without metadata, and media is served only to members who may read the post. Deleting or unpublishing the post removes or hides its media. |

### Decisions that affect more than one feature

| Event | Proposed behavior |
| --- | --- |
| Member unpublishes a post | Hide the post, comments, likes, counts and associated activity from others. Warn the owner that republishing restores surviving interactions. Let members remove their own comments or likes from a private history without revealing the hidden parent. |
| Member deletes a post | Explain that likes and comments will be removed before confirmation. Delete associated likes, comments and activity in the same transaction. |
| Member deletes their account | Remove their profile, incoming and outgoing follows, posts and associated threads, likes and comments on other posts and linked activity. Update affected counts. Preserve unrelated content. |
| Member unfollows someone | Remove the relationship from both lists and update both counts. Keep any reverse follow, comments and likes. The unfollowed author’s profile stays accessible to members. |
| Member mutes someone | Hide that author’s contributions and activity for the muting member. Muting does not restrict what the other person can read. |
| Operator hides content | Exclude it from member lists, direct reads, counts and activity. Restrict review records to the operator. Decide retention before collecting reports. |

**Implementation constraints.** Keep the existing Next.js gateway, FastAPI modular monolith, PostgreSQL and Alembic. FastAPI enforces visibility on every read and write. Keep email addresses, draft text and credentials out of public responses and analytics. Use the existing responsive web interface with keyboard-accessible actions, useful empty states and visible errors. Introduce another service only when a measured problem justifies its cost.

## How we decide whether to continue

Use a proposed seven-day observation window after the first five testers join. Exclude test fixtures and automated checks. Record only aggregate counts and voluntary feedback. No third-party analytics is required.

| Question | Proposed target | Evidence |
| --- | --- | --- |
| Can people get started? | At least 4 of the first 5 testers publish or comment without coaching in their first session. | Observe the first session with consent and record pass or help needed. |
| Can people find an author again? | At least 4 of the first 5 testers can like a post, follow its author and find another post from that author in Following without help. | Observe a task with two published posts and one private draft. Confirm the draft stays hidden. |
| Do conversations happen? | At least 3 distinct posts receive a comment from someone other than the author within 48 hours. | Count eligible post IDs with a qualifying comment. Include only posts published in the first five days. |
| Do people return? | At least 3 of the first 5 testers publish or comment on two distinct local dates during the week. | Count distinct authors by date in Asia/Kuching. Use a voluntary check-in if the data is unavailable. |
| Can people predict visibility? | All five testers correctly identify the audience for drafts, posts and comments. No confirmed unauthorized access. | Ask before publishing. Run two-account checks for every visibility transition. |

A privacy or ownership failure pauses the pilot. If participants publish but do not comment, observe them opening a post and ask what stopped them. If they comment but do not return, test Activity discovery before adding notifications. These thresholds guide a small pilot and cannot establish wider demand.

## Scope boundaries and decisions

- **Later, if requested by testers** — profile editing, search, email notifications and media.
- **Outside this pilot** — direct messages, nested comments, comment likes, ranked recommendations, native apps, payments and a general public launch.
- **Sprint 3** — moving a post to drafts hides its interactions. Members can still remove their own interactions through private history. Republishing restores the remaining interactions. Deleting the post removes them permanently.
- **Before Sprint 4** — confirm that follower counts are public and signed-in members can browse both relationship lists.
- **Before recruitment** — confirm open registration and members-only visibility are acceptable, identify the moderation contact, agree on report retention and set a hosting budget and end date. If access must be restricted, put membership ahead of Activity.
