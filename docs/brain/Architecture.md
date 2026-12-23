---
tags: [threadnest, architecture]
---
# Architecture

A members-only short-post app: a FastAPI monolith plus a Next.js app. No microservices, queues or Redis; PostgreSQL also holds the rate-limit counters.

```mermaid
flowchart LR
    Browser -->|same-origin /api/*, HttpOnly cookie| Next[Next.js gateway]
    Next -->|Bearer JWT| API[FastAPI]
    API --> PG[(PostgreSQL)]
    API -->|put, delete, sign links| Media[(S3 or local folder)]
    Browser -.->|signed photo links when hosted| Media
    API -.->|SMTP after the response| Mail[Mailpit locally]
```

| Part | Where | Owns |
| --- | --- | --- |
| API | `backend/app` | All business rules and authorization |
| Web | `frontend/src` | Presentation, and the [Gateway](Gateway.md) that holds the session |
| Infra | `infra/aws`, `scripts` | [Deploys and AWS](Deploys%20and%20AWS.md) |

## Backend modules

| File | Job |
| --- | --- |
| `backend/app/main.py` | Routers, and the 422 handler that strips echoed input |
| `backend/app/dependencies.py` | `get_current_user`, `get_optional_user` |
| `backend/app/security.py`, `backend/app/account_tokens.py` | [Auth and sessions](Auth%20and%20sessions.md) |
| `backend/app/rate_limits.py` | [Moderation and rate limits](Moderation%20and%20rate%20limits.md) |
| `backend/app/storage.py` | [Photos](Photos.md) |
| `backend/app/mail.py` | Plain SMTP. Failures are logged, never raised. |
| `backend/app/routers/posts.py` | Posts, plus the helpers other routers share |

The shared helpers in `backend/app/routers/posts.py` are the ones to reuse: `readable_by`, `visible_post`, `require_author`, `with_counts`, `page_of`, `page_params`, `insert_once` and `notify`.

See also [Data model](Data%20model.md), [Visibility rules](Visibility%20rules.md).
