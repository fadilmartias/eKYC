---
paths:
  - "Dockerfile*"
  - "compose*.y*ml"
  - "docker-compose*.y*ml"
  - ".dockerignore"
---

# FastAPI Docker (overlay on general/rules/docker.md)

## Image

- Pin the base: `python:3.13-slim-bookworm` (exact minor, never `latest`) and the uv image (`ghcr.io/astral-sh/uv:<version>`), copied in with `COPY --from=`.
- Builder stage: copy `pyproject.toml` and `uv.lock`, then `uv sync --frozen --no-dev --no-install-project` with a cache mount (`--mount=type=cache,target=/root/.cache/uv`). Then copy the source and run `uv sync --frozen --no-dev` again. Set `UV_COMPILE_BYTECODE=1` and `UV_LINK_MODE=copy`.
- Runtime stage: copy only `/app/.venv` and the source from the builder. No uv, compiler, or dev group. Put `/app/.venv/bin` on `PATH`.
- `PYTHONUNBUFFERED=1` and `PYTHONDONTWRITEBYTECODE=1` (bytecode is already compiled in the builder).
- Run as a non-root user (`USER app`).
- Named targets in one Dockerfile: `dev` (dev group, source mounted), `server`, `worker`, `migrate` (or reuse `server` with another command).
- `CMD ["fastapi", "run", "--proxy-headers", "--port", "8000", "app/main.py"]`, exec form, so uvicorn is PID 1 and receives `SIGTERM`.

## Processes

- One process per container. Scale with replicas (compose `deploy.replicas`, Kubernetes). Pass `--workers N` to `fastapi run` only for a single host with no orchestrator, and size it to the CPU limit.
- The worker is a separate service from the same image: `taskiq worker app.delivery.queue.broker:broker`. A scheduler is its own single-replica service.
- Never run migrations in the server `CMD` or entrypoint.

## Health and shutdown

- `/healthz` (liveness, cheap, no dependencies) and `/readyz` (checks DB and Redis, short timeouts).
- The slim image has no `curl`. Use the orchestrator's HTTP probe, or `HEALTHCHECK CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"]`.
- On `SIGTERM` uvicorn stops accepting requests and the `lifespan` shutdown block disposes the engine, Redis, and the HTTP client. Set `stop_grace_period` above the longest request. The worker finishes or re-queues in-flight tasks on shutdown.

## Compose (dev)

- Services: `server` (target `dev`, bind-mounted source, `fastapi dev --host 0.0.0.0`), `worker`, `postgres` and `redis` (with healthchecks and named volumes).
- Keep `.venv` out of the bind mount: mount only `./app` and `./tests`, or add an anonymous volume at `/app/.venv`, so the host's virtualenv never shadows the container's.
- File events do not cross bind mounts on Windows/macOS: set `WATCHFILES_FORCE_POLLING=true` in `dev`, or use compose `develop.watch`.
- `migrate`: one-off service from the same image running `alembic upgrade head`. `server` and `worker` use `depends_on: migrate: condition: service_completed_successfully`.
- `.env` is created from `.env.example`. No secrets in `compose.yaml`.

## `.dockerignore`

`.git`, `.venv`, `__pycache__`, `*.pyc`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.env*` (except `.env.example`), `tests/` for the production build, local `openapi` scratch files.
