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
    API -.->|after the response| Mail[Mailpit locally, SES on AWS]
```

| Part | Where | Owns |
| --- | --- | --- |
| API | `backend/app` | All business rules and authorization |
| Web | `frontend/src` | Presentation, and the [[Gateway]] that holds the session |
| Infra | `infra/aws`, `scripts` | [[Deploys and AWS]] |

## Backend modules

| File | Job |
| --- | --- |
| `backend/app/main.py` | Routers, and the 422 handler that strips echoed input |
| `backend/app/dependencies.py` | `get_current_user`, `get_optional_user` |
| `backend/app/security.py`, `backend/app/account_tokens.py` | [[Auth and sessions]] |
| `backend/app/rate_limits.py` | [[Moderation and rate limits]] |
| `backend/app/storage.py` | [[Photos]] |
| `backend/app/mail.py` | SMTP to Mailpit locally, the SES API on AWS. Failures are logged, never raised. |
| `backend/app/routers/posts.py` | Posts, plus the helpers other routers share |

The shared helpers in `backend/app/routers/posts.py` are the ones to reuse: `readable_by`, `visible_post`, `require_author`, `with_counts`, `page_of`, `page_params`, `insert_once` and `notify`.

See also [[Data model]], [[Visibility rules]].
