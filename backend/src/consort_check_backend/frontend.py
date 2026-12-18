"""Serving the built frontend (a static single-page app) from the backend.

The frontend's SPA build (`SPA_BUILD=1 npm run build`) writes `.output/public/`:
an HTML shell (`_shell.html`), hashed assets under `assets/`, and a few files
like `favicon.ico`. Real files are served as-is; every other non-API path gets
the shell, so client-side routes like `/check/demo` survive a page reload.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse

SHELL_NAMES = ("_shell.html", "index.html")


def mount_frontend(app: FastAPI, directory: str | Path) -> None:
    """Serve `directory` at `/`. Call after the API routers so they take precedence."""
    root = Path(directory).resolve()
    shell = next((root / n for n in SHELL_NAMES if (root / n).is_file()), None)
    if shell is None:
        raise RuntimeError(f"FRONTEND_DIR={directory} has no {' or '.join(SHELL_NAMES)}; build the frontend first.")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            # Files under assets/ have content hashes in their names, so they never change.
            immutable = file.is_relative_to(root / "assets")
            return FileResponse(file, headers={"Cache-Control": "public, max-age=31536000, immutable"} if immutable else None)
        return FileResponse(shell, headers={"Cache-Control": "no-cache"})
