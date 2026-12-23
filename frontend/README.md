# Threadnest frontend

A minimal monochrome interface built with Next.js App Router, TypeScript,
Tailwind CSS, and shadcn/ui (Radix). Manrope is self-hosted, and the interface
supports desktop, tablet, and mobile navigation.

## Run locally

Use Node.js 24 LTS and npm. From the repository root, start the updated backend:

```powershell
python3 scripts/setup_docker_env.py
docker compose up --build --detach --wait
```

Then, in another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:3000** (or **http://127.0.0.1:3000**). Keep the same
hostname during a session because cookies are scoped to that hostname. The default
backend address is `http://127.0.0.1:8001`, matching Docker. Register an account in this database;
it is separate from the native and AWS databases.

For a native backend on port 8000, copy `.env.example` to `.env.local` and set
`API_BASE_URL=http://127.0.0.1:8000`. Restart Next.js after changing environment
variables. `API_BASE_URL` is server-only; never put secrets in `NEXT_PUBLIC_*`.

## Features

- Register, sign in, and sign out.
- Try the landing page without fetching posts. Sign in to read the feed and individual posts.
- Create, edit, delete, and publish posts, or move a published post to drafts.
- Browse your published posts and private drafts.
- View your account details and post counts.
- Retry failed requests and confirm deletion or discarding unsaved text.
- Unsent text in the New post composer is kept in this browser's localStorage
  (per account). Posting, saving a draft, discarding, signing out or deleting
  the account clears it. If a session simply expires, the text stays so that
  account can finish it after signing back in. Press `n` anywhere outside a text field to start a new post.
- Home checks for newer posts every minute and offers a "new posts" button
  instead of reordering the list while you read. Posts longer than six lines
  fold, with "Read more" opening the full post.
- "Move to drafts" can be undone from its confirmation message.

Members can like posts and comment on them. Following and profile editing are future work.

## API and sessions

The browser calls same-origin Next.js route handlers under `/api`. Those handlers
call FastAPI and keep the JWT in an HttpOnly, SameSite=Lax cookie, marked Secure
in production. Tokens are never returned to browser JavaScript or stored in
localStorage. Mutation requests must have a matching Origin. Requests and session
responses use `no-store`; cached client data is cleared on sign-in and sign-out.

No browser-to-FastAPI CORS configuration is needed for this arrangement. With a
production reverse proxy, set `APP_ORIGIN` to the exact public HTTPS frontend
origin and set `API_BASE_URL` to the backend origin. Serve the production frontend
over HTTPS so its Secure session cookie works.

Sign-out clears the browser cookie. A copied token can still work until its
30-minute expiry or account deletion. The Account page asks for the current
password before deleting all owned posts, drafts and the account. The gateway
checks the request origin and clears the session on successful deletion.

The Home, Your posts and Drafts views read pages of 20 through
`/api/posts` and `/api/posts/mine?published=true|false`,
with Load more, retry and an end-of-list line. The navigation and Account page share totals
from the request for up to two recent drafts. `src/lib/feeds.ts` refreshes every loaded page after an
edit, publication or deletion, and clears all cached posts on sign-in and
sign-out. The views also use the `author_username` fields from FastAPI.

Author names link to `/people/{username}`, a read-only profile with the
member's username, published post count and published posts, read through
`/api/people/{username}` and `/api/people/{username}/posts`. Legacy posts
without an author have no link. `peopleKey` in `src/lib/feeds.ts` keeps
each visited profile's pages in step with likes and edits.

Profiles show follower and following counts and a Follow / Follow back /
Following button (none on your own). `/people/{username}/followers` and
`/following` list people 20 at a time with the same button. Following goes
through `PUT`/`DELETE /api/people/{username}/follow`, then `refreshPeople`
reloads profile counts, every loaded list and the Following feed.

Private accounts (Sprint 8, P11). Your account has a "Who can see your posts"
choice, All members or Followers you approve, saved through
`PUT /api/account/privacy`. On a private account you don't follow, the profile
keeps its name, picture and counts but shows "This account is private." in
place of posts, and the follower lists stay closed; `isLocked` in
`profile-view.tsx` decides this, so those lists are never requested. Follow
becomes Requested until the owner answers; clicking Requested cancels. On your
own Followers list, Remove calls `DELETE /api/account/followers/{username}`.

Photos (Sprint 9, P12). The composer's Add photos button takes up to 4 JPG,
PNG or WebP files. `lib/photos.ts` turns each one upright, shrinks it to 2,048
px and re-encodes it as a JPEG in the browser, then sends it to
`POST /api/photos` (4 MB cap; the API re-encodes it again and strips any
metadata). Posting sends the uploaded IDs as `photo_ids`; editing sends the
current list, and an edit without it (such as Move to drafts) keeps them.
`PhotoGrid` shows 1–4 photos with their width and height, so the layout holds
while they load. Their links expire after 5 minutes: hosted ones point at S3,
local ones go through `/api/media/posts/{id}.jpg` (`photoSrc`). A photo that
fails to load refreshes the feeds once for new links. Unsent photos aren't kept
with the saved draft text.

Home has Everyone and Following tabs. `/following` (signed in only) reads
`/api/posts/following`: published posts from the people you follow, 20 at a
time, with a "You follow N people" panel beside it. With no one followed it
links back to Home.

`/activity` (signed in only, design screen 16) reads `/api/activity` 20 at a
time and groups loaded entries into New (unread) and Earlier. Opening an entry
links to the post or the follower's profile and marks only that entry read
through `PUT /api/activity/{id}/read`. New followers get a Follow back button;
follow requests get Approve and Decline (`PUT`/`DELETE
/api/account/follow-requests/{username}`), and an approved request becomes a
new follower entry.
`activityKey` in `src/lib/feeds.ts` is cleared on sign-in and sign-out, and
`refreshPeople` reloads it after a follow.

The unread count (`/api/activity/unread`, `unreadKey`) shows as a pill on
Activity in the side nav and on the phone tab bar, where Activity replaces
Drafts (drafts stay on the Your posts tab). It refreshes on window focus and
every 60 seconds, after opening an entry and after **Mark all as read**
(`PUT /api/activity/read`), and is cleared with the rest of the cache on
sign-out.

Operators (`is_operator` on the session user) get Hide post or Un-hide post
in any published post's `…` menu. It asks for a reason (1–500 characters) and
calls `PUT /api/posts/{id}/hidden`. Hidden posts carry a “Hidden by an
operator” badge, which their author also sees. `/moderation` (desktop nav, operators
only; members get the not-found page) reads `/api/moderation` 20 at a time
with `moderationKey`, cleared with the rest of the cache. Browser tests grant
the role with `python3 scripts/test-backend.py operator <username>`, which
reaches the test API's database through `BROWSER_TEST_DIR` (set by
`playwright.config.ts`).

Account access (design screen 19): **Forgot password?** on sign-in opens
`/forgot-password`, which posts to `/api/auth/forgot-password`. The answer is
the same for every email, and **Send again** waits 60 seconds. Emailed links
carry the token in the URL fragment (`#token=…`). `/reset-password` and
`/verify-email` read the token once, remove it from the address bar, and send
it to `/api/auth/reset-password` (which then signs in with the new password)
or `/api/auth/verify-email`. A used or expired link shows “This link has
expired.” with a way to get a new one. Until the email is verified, Your
account shows a Verify banner that calls `/api/account/verification`. After too
many failed sign-ins, the alert links to `/forgot-password`. In browser tests,
`scripts/test-backend.py` runs a small SMTP catcher that appends each email to
`mail.jsonl` in `BROWSER_TEST_DIR`, and the tests read the links from there.

Published posts show a like button and count in every feed and on the post
page. A click updates the cached feeds and post at once through
`updateCachedPost`, then calls `PUT` or `DELETE /api/posts/{id}/like`.
The server returns the confirmed count. On failure the card restores the previous
count and pressed state and offers **Retry like** or **Retry unlike**. Drafts show no like button.

Cards also show a comment count that links to the post's comments. The post
page lists comments oldest first, 20 at a time, with a box for a new one
(1–1,000 characters). The browser picks a `client_id` for each new comment and
keeps it until the comment is saved, so resending after a lost answer can't
post twice. Members edit and delete their own comments. The post's owner closes
or reopens comments from the post menu; closed comments stay readable and
their authors can still delete them. Gateway routes:
`/api/posts/[id]/comments`, `/api/posts/[id]/comments/[commentId]` and
`/api/posts/[id]/comments-open`; a 409 from them means comments are closed.

The account page links to `/history`, a private list of the member's own likes
and comments with Unlike and Delete. Posts hidden from them show as “A post
that’s no longer available”. Choosing **Only you** while editing a published post warns the owner before saving.
Moving a post to drafts hides its likes and comments. Republishing restores only those that remain. Gateway routes:
`/api/account/history/[kind]` and `/api/account/history/[kind]/[id]`, where
`kind` is `likes` or `comments`.

Pushes to `sprint/10` release the backend
before the Amplify preview in Tokyo. See the
[hosting and deployment guide](../infra/aws/frontend-deployment.md).

## Hosting build

`npm run build:hosting` uses the pinned Amplify Next.js adapter and produces
`.amplify/` from the normal production build. CI tests the source and promotes
that packaged output only after the backend release succeeds. The hosting app
uses the existing FastAPI API and authentication; it does not create an Amplify
database or sign-in service.

## Validation

Stop an existing `npm run dev` process before starting browser tests, then restart
it afterward. Install backend development dependencies as described in the
[root testing guide](../README.md#automated-validation).

```powershell
npm run lint
npm run build
npm run typecheck
npm run format:check
npx playwright install chromium
npm run test:e2e
```

The browser suite starts a separate FastAPI process with a temporary SQLite
database, random JWT key, and migrated schema, plus Next.js on port 3100.
It covers two-account draft privacy, ownership, publishing/deleting, sessions,
cross-origin mutation rejection, both local hostnames without an origin override,
request retries, and mobile unsaved-change flows.
Neither the normal local database nor AWS is used. Install backend development
dependencies first; the runner uses `../backend/venv/bin/python`, or
`BACKEND_PYTHON` when set, or the invoking Python otherwise. Ports 8012 and 3100
must be free. CI installs Chromium with its required Linux system dependencies.

A production build uses standalone output. `npm run start` also serves a normal
local build; production hosting must supply environment variables and HTTPS.
