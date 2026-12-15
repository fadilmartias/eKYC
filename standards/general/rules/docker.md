---
paths:
  - "**/Dockerfile*"
  - "**/compose*.y*ml"
  - "**/docker-compose*.y*ml"
  - "docker/**"
  - "**/.dockerignore"
---

# Docker-ready (principles)

Every project builds and runs from a Dockerfile, and runs locally from a compose file.

- Multi-stage Dockerfile, small final image, **pinned base tags** (never `latest`), non-root user.
- `.dockerignore` excludes VCS data, `.env*`, dependency dirs, build output, and local caches.
- Order layers for cache: dependency manifests first, then source. Install dependencies from the lockfile in frozen mode.
- `CMD`/`ENTRYPOINT` in exec form (JSON array); a shell entrypoint ends with `exec "$@"`. Otherwise the app is not PID 1 and never receives `SIGTERM`.
- Config comes from environment variables only. Commit `.env.example`. No secrets in the image, in build args that end up in layers, or in committed compose files.
- One process per container. App, queue worker, and scheduler are separate services from the same image with different commands.
- Logs go to stdout/stderr. Handle `SIGTERM`: stop accepting work, finish in-flight requests/jobs within a timeout, then exit. Set a matching `stop_grace_period`.
- Health: a cheap liveness endpoint and a readiness check that verifies required dependencies (DB, Redis). The healthcheck tool must exist in the image.
- Compose for dev: source bind mount with hot reload, DB/Redis with named volumes and healthchecks, `depends_on` with `condition: service_healthy`.
- Production image has no dev tools and is immutable. Migrations run as a one-off command/job, not on every replica start.
- Done for a new service includes `docker compose build` and a passing `docker compose up` smoke check.
