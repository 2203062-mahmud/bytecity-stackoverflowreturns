# syntax=docker/dockerfile:1
# One image: the backend, which also serves the built front end. Postgres runs separately.

# Both Python stages use the same Alpine, so packages built in one work in the other.
FROM alpine:3.22 AS python
RUN apk add --no-cache python3 \
    && cd /usr/lib/python3.12 && rm -rf ensurepip idlelib lib2to3 pydoc_data turtledemo


FROM node:22-alpine AS frontend
WORKDIR /srv/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build


FROM python AS packages
RUN apk add --no-cache binutils
COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /usr/local/bin/uv
ENV UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
# Debug symbols, C sources and test helpers are a third of the size, and nothing uses them here.
# Bytecode is left out too: it would add 20 MB to start in 2 seconds, not 6.
RUN find .venv -name '*.so*' -type f -exec strip --strip-unneeded {} + \
    && find .venv -name '*.py[xi]' -delete -o -name '*.pxd' -delete -o -name '*.[ch]' -delete \
    && cd .venv/lib/python3.12/site-packages \
    && rm -rf alembic/testing greenlet/tests sqlalchemy/testing


FROM python
RUN adduser -D -H app
# The same layout as the repository: the backend looks for the front end next to itself.
WORKDIR /srv/backend
COPY --from=packages /srv/backend/.venv .venv
COPY --from=frontend /srv/frontend/dist ../frontend/dist
COPY backend/alembic.ini ./
COPY backend/migrations migrations
COPY backend/app app

# FORWARDED_ALLOW_IPS: believe the host's proxy about https and the client's address, but only
# from private networks. Without it, the Origin check refuses every login behind https.
ENV PATH=/srv/backend/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    FORWARDED_ALLOW_IPS=127.0.0.1,10.0.0.0/8,100.64.0.0/10,172.16.0.0/12,192.168.0.0/16,fc00::/7
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s \
    CMD wget -qO /dev/null "http://127.0.0.1:$PORT/healthz"

# One process only: each run has one worker, and it lives in this process.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port $PORT --timeout-graceful-shutdown 5"]
