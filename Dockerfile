# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.11.27 AS uv

FROM python:3.13-slim-bookworm AS base
# libgomp1: onnxruntime needs the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app \
    && mkdir /app /data /models && chown app:app /app /data /models
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH" \
    FACE_MODEL_ROOT=/models FACE_DB_PATH=/data/embeddings.sqlite3
WORKDIR /app

FROM base AS builder
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

FROM builder AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
CMD ["fastapi", "dev", "--host", "0.0.0.0", "--port", "8000", "src/app/main.py"]

FROM base AS server
COPY --from=builder --chown=app:app /app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"]
CMD ["fastapi", "run", "--proxy-headers", "--port", "8000", "src/app/main.py"]
