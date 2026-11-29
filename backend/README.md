# CONSORT Check backend

A FastAPI implementation of [`../openapi.yaml`](../openapi.yaml). All data is kept in memory, so it is lost when the server restarts.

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
| `store.py` | Thread-safe in-memory store (users, tokens, checks), 24 h retention, `seed()` |
| `auth.py` | scrypt password hashing, bearer tokens, `OptionalUser` / `CurrentUser` dependencies |
| `seed.py` | Checklist definitions, the demo manuscript and canned results (ported from the frontend mock) |
| `processing.py` | Parsing of text, DOCX and PDF; the keyword checker; the background job |
| `export.py` | DOCX and PDF checklist export |
| `routers/` | `auth`, `checklists`, `checks` |
| `main.py` | `create_app()`: CORS, readable 422 errors, routers |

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
| `SEED` | `1` | `0` starts with an empty store |

## Limitations

- The checker matches keywords. It stands in for a real model-based checker and gives the right response shapes with real evidence offsets.
- There is no rate limiting yet (the spec allows a 429 on `POST /api/checks`).
- Storage is in memory and per process, so run a single worker.
