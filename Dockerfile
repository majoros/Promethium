# syntax=docker/dockerfile:1.7
#
# Production API image. Runs migrations, then uvicorn on port 8000.
# Postgres is a separate container; see deploy/docker-compose.yml.

FROM python:3.15-alpine AS builder

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1

# asyncpg and argon2 have no musl wheels for this Python yet; build them here
# so the runtime stage needs no compiler.
RUN apk add --no-cache build-base libpq-dev && pip install --no-cache-dir uv

WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project


FROM python:3.15-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PATH="/opt/venv/bin:${PATH}" \
    APP_PORT=8000 \
    WEB_CONCURRENCY=2

RUN apk add --no-cache tini && adduser -D promethium

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=promethium:promethium src ./src

COPY <<'EOF2' /usr/local/bin/run-api
#!/bin/sh
set -eu
echo "[run-api] Applying migrations"
alembic -c /app/src/promethium/alembic.ini upgrade head
echo "[run-api] Starting on port ${APP_PORT} with ${WEB_CONCURRENCY} workers"
exec uvicorn promethium.applications.api:app \
    --host 0.0.0.0 \
    --port "${APP_PORT}" \
    --workers "${WEB_CONCURRENCY}" \
    --proxy-headers \
    --forwarded-allow-ips '*'
EOF2
RUN chmod 755 /usr/local/bin/run-api

USER promethium
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD wget -qO- "http://127.0.0.1:${APP_PORT}/api/v1/health" || exit 1

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["run-api"]
