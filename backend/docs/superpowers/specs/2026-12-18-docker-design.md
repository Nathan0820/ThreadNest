# Docker development environment

## Intent and approach

Provide a repeatable local Compose environment for Threadnest, retaining native Python setup as an alternative. The user explicitly requested implementation while the ownership PR remains unmerged. Docker branch is temporarily stacked on the ownership branch because migration code is required; do not merge either PR or change sprint/1.

Use a multi-stage Python 3.12 image: compile wheels with libpq headers in the builder, install wheels with only libpq runtime libraries in a non-root final image. Only application, migrations, and operational scripts enter the image. Keep frontend as a placeholder.

## Services and behavior

- PostgreSQL 18 in a named volume mounted at /var/lib/postgresql, matching its version-specific data layout. No database port exposed to host.
- Migration job waits for healthy PostgreSQL, runs alembic upgrade head, and exits. API waits for successful migrations. Use Python exec-form commands so signals reach the API process.
- API listens on 0.0.0.0:8000 internally, exposed only at 127.0.0.1:8001 by default. Configurable host port supports parallel native setup. HTTP health check uses Python standard library.
- Root .env stores Docker credentials; backend/.env remains native-only. Generated passwords and JWT secrets are independent and retained across restarts. A setup script writes root .env only if absent, never overwrites it, and never prints secrets.
- Pass database password through PGPASSWORD, avoiding password interpolation into a URL. Compose explicitly selects the container database host; never connect Docker to the host database by default.
- Fail configuration when required credentials are absent. Bind no source files by default; rebuild to apply code changes. No production deployment, TLS, frontend image, or automatic copying of native data in this step.

## Verification

Validate Compose config without printing secrets; build and run an isolated Compose project; test registration/login/current-user/post ownership through container networking; restart and verify records persist; ensure migration failure blocks API startup; inspect runtime user and image contents for secrets. Shut down only the disposable smoke-test project and its own volume. Existing native PostgreSQL data and running server stay intact.
