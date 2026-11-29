"""FastAPI application factory."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import routers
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
    app = FastAPI(
        title="CONSORT Check API",
        version="0.1.0",
        description="Backend for CONSORT Check. See openapi.yaml at the repo root.",
    )
    app.state.settings = settings
    app.state.store = Store()
    if settings.seed:
        seed(app.state.store)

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
        return {"status": "ok"}

    app.include_router(routers.auth.router)
    app.include_router(routers.checklists.router)
    app.include_router(routers.checks.router)
    return app


app = create_app()
