---
tags: [threadnest, frontend, security]
---
# Gateway

Route handlers in `frontend/src/app/api/**` are the only way the browser reaches FastAPI. Helpers are in `frontend/src/lib/server/api.ts`.

## Every handler
1. Mutations: `assertSameOrigin(request)`.
2. `requiredToken()`.
3. `readBody(request, schema)` for JSON (16 KB cap, strict zod schema from `frontend/src/lib/validation.ts`), or `readBytes(request, limit)` for binary.
4. `backend()` or `backendResponse()`: no-store, no redirects, 10-second timeout, friendly error messages.
5. Return `json()`. In the `catch`, return `errorResponse(error, true)`, which clears the cookie on a 401 and logs anything unexpected.
6. Check path values with `postId()` or `username()`. Forward paging with `withPage()`.

A short example to copy: `frontend/src/app/api/photos/route.ts`.

## Session
The JWT lives in the HttpOnly `threadnest_session` cookie (SameSite=Lax, Secure in production, 30 minutes at most). It never reaches client JavaScript or localStorage. See [Auth and sessions](Auth%20and%20sessions.md).

## Client address
FastAPI only sees the gateway's address. With `GATEWAY_SECRET` set on both sides, the gateway forwards the browser's address for per-address limits; without it those limits are skipped. See [Moderation and rate limits](Moderation%20and%20rate%20limits.md).

Used by [Frontend](Frontend.md).
