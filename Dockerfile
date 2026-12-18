# CONSORT Check: one image with the FastAPI backend serving the built frontend.
#
#   docker build -t consort-check .
#   docker run -p 8000:8000 -v consort-data:/data consort-check
#   -> http://localhost:8000 (API under /api, docs at /docs)
#
# SQLite on the /data volume by default; for Postgres pass a URL instead:
#   docker run -p 8000:8000 -e DATABASE_URL=postgresql://user:pass@host:5432/db consort-check

# ---------- 1. Build the frontend as a static single-page app ----------
FROM node:24-slim AS frontend

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# SPA_BUILD makes TanStack Start emit a static shell + assets in .output/public
RUN SPA_BUILD=1 npm run build


# ---------- 2. Python image: backend + frontend files ----------
FROM python:3.14-slim AS app

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

# Dependencies first, so code changes don't reinstall them.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ ./
RUN uv sync --frozen --no-dev

COPY --from=frontend /app/.output/public /app/frontend

RUN useradd --system --uid 1000 --home /app app \
    && mkdir /data && chown app /data
USER app

ENV PATH="/app/backend/.venv/bin:$PATH" \
    FRONTEND_DIR=/app/frontend \
    DATABASE_URL=sqlite:////data/consort_check.db \
    STAGE_DELAY=0

VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"

# One worker: background checks run in-process.
CMD ["uvicorn", "consort_check_backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
