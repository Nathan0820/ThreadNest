---
tags: [threadnest, backend, feature]
---
# Activity

A private inbox of follows, follow requests, likes and comments. Code: `backend/app/routers/activity.py`.

- Each entry is written in the same transaction as the action, through `notify()`. Acting on your own post adds nothing.
- Undoing the action deletes the entry. Deleting the post, comment or either account cascades.
- Approving a request turns its entry into a `follow`.
- Entries on drafted or hidden posts disappear and return on republish. The list and the unread count share one filter, so the badge never promises an entry you can't see.
- Mark all as read includes hidden entries, so republishing doesn't bring old news back as new.
- Someone else's entry is a 404.

**Adding a kind:** change the `ck_activities_kind` constraint in a migration, the response schema and `frontend/src/components/activity-view.tsx`.

It is a stored table because building the list on the fly took 4.2 ms against 0.08 ms. Related: [Likes and comments](Likes%20and%20comments.md), [Follows and private accounts](Follows%20and%20private%20accounts.md), [Data model](Data%20model.md).
