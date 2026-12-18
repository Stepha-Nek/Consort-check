# CONSORT Check backend

A FastAPI implementation of [`../openapi.yaml`](../openapi.yaml). Data is stored in a database through SQLAlchemy: SQLite by default (`./consort_check.db`), or any database set with `DATABASE_URL`.

```bash
uv sync
make run                         # http://localhost:8091, docs at /docs
make test                        # tests
```

Point the frontend at it with `VITE_API_URL=http://localhost:8091`.

## Layout

| Module | Contents |
|---|---|
| `models.py` | Pydantic models for every schema in the spec |
| `db.py` | SQLAlchemy tables (`users`, `tokens`, `checks`), `make_engine()` with per-backend settings |
| `store.py` | `Store`: data access for users, tokens and checks, 24 h retention, idempotent `seed()` |
| `auth.py` | scrypt password hashing, bearer tokens, `OptionalUser` / `CurrentUser` dependencies |
| `seed.py` | Checklist definitions, the demo manuscript and canned results (ported from the frontend mock) |
| `processing.py` | Parsing of text, DOCX and PDF; the keyword checker; the background job |
| `export.py` | DOCX and PDF checklist export |
| `routers/` | `auth`, `checklists`, `checks` |
| `frontend.py` | Serves the built frontend (static SPA) when `FRONTEND_DIR` is set |
| `main.py` | `create_app()`: CORS, readable 422 errors, routers, optional frontend |

## Seed data

| What | How to reach it |
|---|---|
| `demo`: a finished CONSORT 2025 check | `/check/demo` in the frontend, no login needed |
| `demo-error`: a failed upload | `/check/demo-error` |
| `demo-private`: a finished CONSORT 2010 check owned by the demo user | needs the demo user's token |
| Demo user | `demo@example.com` / `demo-password` |

## Auth

Auth is optional so the current frontend, which sends no `Authorization` header, keeps working. Anonymous checks work as capability URLs: anyone with the id can use them. A check created with `Authorization: Bearer <token>` belongs to that user. Only the owner can then use it (401 without a token, 404 for other users). See the spec's description for the details.

## Settings (environment variables)

| Variable | Default | |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:8080,http://localhost:3000` | comma-separated |
| `STAGE_DELAY` | `1.0` | seconds per processing stage, so the progress UI is visible |
| `SEED` | `1` | `0` skips adding the demo data. Seeding is idempotent and re-creates demo checks that have expired |
| `FRONTEND_DIR` | unset | directory with the built frontend (`frontend/.output/public`); the backend then serves it at `/` |
| `DATABASE_URL` | `sqlite:///./consort_check.db` | any SQLAlchemy URL; `sqlite://` is an in-memory DB |

## Limitations

- The checker matches keywords. It stands in for a real model-based checker and gives the right response shapes with real evidence offsets.
- There is no rate limiting yet (the spec allows a 429 on `POST /api/checks`).

## Docker

The `Dockerfile` at the repo root builds the frontend as a static single-page app (`SPA_BUILD=1 npm run build`) and serves it from this backend, so the whole app is one container on one port:

```bash
docker build -t consort-check .
docker run -p 8000:8000 -v consort-data:/data consort-check   # http://localhost:8000
```

The SQLite database lives in `/data` (keep it on a volume). Set `DATABASE_URL` to use another database, and `CORS_ORIGINS` is not needed since the frontend is same-origin.

## Database

Tables are created on start-up (`Base.metadata.create_all`) if missing. Only portable column types are used, so another database just needs its driver and a URL, e.g. for Postgres:

```bash
uv add 'psycopg[binary]'
DATABASE_URL=postgresql+psycopg://user:password@localhost/consort_check make run
```

Item results and parsed manuscripts are stored as JSON columns on `checks`. There are no migrations yet: `create_all` won't alter existing tables, so add Alembic before changing the schema of a database you want to keep.
