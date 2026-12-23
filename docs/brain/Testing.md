---
tags: [threadnest, workflow]
---
# Testing

Commands are in `CLAUDE.md`.

| Suite | What it needs | Notes |
| --- | --- | --- |
| Backend | Nothing | `unittest`, never pytest. Subclass `ApiTestCase` in `backend/tests/base.py`: fresh migrated SQLite and a temporary photo folder per test. |
| PostgreSQL | `TEST_POSTGRES_MIGRATIONS=1` and a database | Real concurrency lives here, in `backend/tests/test_postgres_migrations.py` |
| Browser | Ports 8012 and 3100 free, `npm run dev` stopped | `frontend/tests/threadnest.spec.ts`, against `frontend/scripts/test-backend.py`, which also catches email |
| Docker, AWS | Docker, or the validators | `scripts/smoke_docker.py`, `scripts/validate_aws.py` |

- Run one browser demo with `npm run test:e2e -- -g "Sprint 8 demo"`.
- Put race tests in the PostgreSQL suite. A threaded one on SQLite was flaky and had to move.
- Patch `os.environ` in deployment-script tests, or they pick up GitHub runner settings.
- For anything about who sees what, test with two accounts and every transition in [Visibility rules](Visibility%20rules.md).

CI runs four required checks: `backend/docs/ci.md`. Related: [Deploys and AWS](Deploys%20and%20AWS.md), [Gotchas](Gotchas.md).
