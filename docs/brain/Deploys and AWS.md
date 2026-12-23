---
tags: [threadnest, infra, workflow]
---
# Deploys and AWS

The live site has run on free plans in Singapore since 23 December 2026. Setup guide: `infra/vercel.md`.

| Part | Where |
| --- | --- |
| Web and API | Two services of one Vercel project, declared in `vercel.json` |
| Database | Neon, PostgreSQL 18 |
| Photos | A private Vercel Blob store. See [Photos](Photos.md) |

- **The API has no public address.** Only the web service has a route; Vercel gives it the API's private address as `API_BASE_URL`.
- **Vercel publishes `main`.** Other branches don't deploy.
- **Migrations run by hand**, before the code that needs them is merged. The app's database role can't change the schema.
- Settings live in Vercel, never in the repository.

## Branches
Feature branches merge into `sprint/N` by PR, and `sprint/N` merges into `main`. A PR that changes only `*.md` files or `docs/` skips the checks (`scripts/release_needed.py`).

## The AWS setup before it
Until then the API and PostgreSQL ran on one `t4g.small` server, with the web app on Amplify and photos in S3, for about USD 25 a month. The project had no users, so it moved to free hosting. The templates, scripts and runbooks stay in `infra/aws/` and `scripts/` as a record; CI no longer deploys with them.

Related: [Testing](Testing.md), [Data model](Data%20model.md), [Decisions](Decisions.md).
