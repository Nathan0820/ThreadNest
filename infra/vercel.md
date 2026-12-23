# Threadnest on Vercel

The website and the API run as two services of one Vercel project, set up in
[`vercel.json`](../vercel.json). The API has no public address: only the website can call it.
PostgreSQL is on Neon and photos are in a private Vercel Blob store. Everything is in Singapore.

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | Neon's direct (not `-pooler`) address, signing in as `threadnest_app` |
| `JWT_SECRET_KEY`, `GATEWAY_SECRET` | Two different random values of at least 32 characters |
| `APP_ORIGIN` | The site's exact address, such as `https://example.vercel.app` |
| `BLOB_READ_WRITE_TOKEN` | Set by Vercel when the store is connected |
| `API_BASE_URL` | Set by Vercel from the binding in `vercel.json`; don't add it by hand |

Without `SMTP_HOST` no email is sent. The live site is <https://threadnest-theta.vercel.app>.

Vercel publishes every push to `main`; other branches don't deploy. To publish by hand, run
`npx vercel@latest deploy --prod` from the repository root.

## Database

Vercel only knows the `threadnest_app` role, so the running app can't change the schema. Schema work
runs by hand from `backend/`, with `DATABASE_URL` set for that one command:

1. Once, on an empty database, as Neon's owner role: set `MIGRATOR_PASSWORD` and `APP_PASSWORD`,
   then run `python -m scripts.bootstrap_database`.
2. For each new migration, as `threadnest_migrator`: run `python -m scripts.migrate_database`
   **before** the code that needs it is deployed.

## Good to know

- Use the direct address. Neon's pooled one refuses the `statement_timeout` option the API sets when it connects.
- The database sleeps after 5 minutes without queries, so the next request is a little slower.
- A request body can be at most 4.5 MB. The gateway already stops photos at 4 MB.
- The free plan is for personal, non-commercial use. Going over a Blob limit blocks photos for 30 days.
