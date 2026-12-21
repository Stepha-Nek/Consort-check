"""FastAPI application factory."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import routers
from .db import DEFAULT_DATABASE_URL, create_schema, make_engine
from .frontend import mount_frontend
from .store import Store, seed


def _env_list(name: str, default: str) -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


@dataclass
class Settings:
    cors_origins: list[str] = field(
        default_factory=lambda: _env_list(
            "CORS_ORIGINS", "http://localhost:5173,http://localhost:8080,http://localhost:3000"
        )
    )
    # Pause between processing stages so the progress UI is visible.
    stage_delay: float = field(default_factory=lambda: float(os.environ.get("STAGE_DELAY", "1.0")))
    seed: bool = field(default_factory=lambda: os.environ.get("SEED", "1") != "0")
    # Any SQLAlchemy URL, e.g. sqlite:///./consort_check.db or postgresql+psycopg://user:pw@host/db
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL))
    # Directory with the built frontend (frontend/.output/public). Unset: API only.
    frontend_dir: str | None = field(default_factory=lambda: os.environ.get("FRONTEND_DIR") or None)


def _validation_message(exc: RequestValidationError) -> str:
    """Turn pydantic's error list into one sentence (the frontend shows `detail` verbatim)."""
    parts = []
    for err in exc.errors():
        loc = [str(x) for x in err.get("loc", ()) if x not in ("body", "query", "path", "form")]
        field_name = ".".join(loc) or "request"
        parts.append(f"{field_name}: {err.get('msg', 'invalid value')}")
    return "Invalid request — " + "; ".join(parts) + "." if parts else "Invalid request."


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    # Creating the engine doesn't connect; the database is first touched at start-up.
    store = Store(make_engine(settings.database_url))

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        create_schema(store.engine)
        store.purge_expired()
        if settings.seed:
            seed(store)
        yield
        store.engine.dispose()

    app = FastAPI(
        title="CONSORT Check API",
        version="0.1.0",
        description="Backend for CONSORT Check. See openapi.yaml at the repo root.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": _validation_message(exc)})

    @app.get("/api/health", tags=["meta"], include_in_schema=False)
    def health() -> dict[str, str]:
        # APP_VERSION is the deployed image tag (set by infra/ec2/stack.yaml), so a deploy can
        # confirm the new version is the one answering.
        return {"status": "ok", "version": os.environ.get("APP_VERSION", "dev")}

    app.include_router(routers.auth.router)
    app.include_router(routers.checklists.router)
    app.include_router(routers.checks.router)
    if settings.frontend_dir:
        mount_frontend(app, settings.frontend_dir)  # last: a catch-all for non-API paths
    return app


app = create_app()
