---
tags: [threadnest, frontend]
---
# Frontend

Next.js App Router, React, Tailwind, shadcn/ui, SWR and zod. **Read `frontend/AGENTS.md` before using a Next API**: this version differs from older releases.

- Pages in `frontend/src/app/*/page.tsx` are thin; the screens are in `frontend/src/components/*-view.tsx`.
- Client code calls only `/api/*`, through `clientRequest` in `frontend/src/lib/client-api.ts`. See [Gateway](Gateway.md).
- `getSession()` is the cached server helper for pages.

## SWR cache
`frontend/src/lib/feeds.ts` owns every list key.

- A filtered `mutate()` skips `useSWRInfinite` lists. Use the helpers: `refreshPosts`, `refreshPeople`, `updateCachedPost`.
- `clearCache` runs on sign-in and sign-out, so no account sees another's posts. **Add any new list key to it.**
- `safeReturnPath` in `frontend/src/lib/validation.ts` lists the pages sign-in may return to. **Add any new page that redirects to `/login?next=`.**

## Design
- Signed-in screens and sign-in pages follow "The Reading Desk": `docs/design/README.md` and `docs/design/screens/`. It wins over the app sections of `DESIGN.md`.
- The landing page keeps its own design.
- Use the CSS variables in `frontend/src/app/globals.css`, never raw hex, so dark mode works.
- Compose the files in `frontend/src/components/ui`, don't edit them.
- Copy is short and friendly, with curly apostrophes (’).

Related: [Feeds and pagination](Feeds%20and%20pagination.md), [Testing](Testing.md).
