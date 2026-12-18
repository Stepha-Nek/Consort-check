"""Integration tests against the real stack in docker-compose.yaml.

The session starts its own compose project (separate name, ports and volume, so
it can run next to a stack you already have up), runs the tests over HTTP and
straight against Postgres, then removes the project and its data.

    uv run pytest integration            # or: make integration (from the repo root)

Environment:
    IT_APP_PORT / IT_DB_PORT   host ports for the test stack (default 18000 / 15432)
    IT_KEEP_STACK=1            leave the stack running afterwards, for debugging
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = "consort-check-it"
APP_PORT = os.environ.get("IT_APP_PORT", "18000")
DB_PORT = os.environ.get("IT_DB_PORT", "15432")
BASE_URL = f"http://localhost:{APP_PORT}"
DB_URL = f"postgresql://sdip:sdip@localhost:{DB_PORT}/sdip"

MANUSCRIPT = (Path(__file__).parent / "manuscript.txt").read_text()


def compose(*args: str) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "compose", "-p", PROJECT, "-f", str(ROOT / "docker-compose.yaml"), *args]
    env = {**os.environ, "APP_PORT": APP_PORT, "DB_PORT": DB_PORT}
    result = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed:\n{result.stdout}\n{result.stderr}")
    return result


def wait_for_app(timeout: float = 90) -> None:
    """Block until the app answers /api/health."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx2.get(f"{BASE_URL}/api/health", timeout=2).status_code == 200:
                return
        except httpx2.HTTPError:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"app not healthy after {timeout}s:\n{compose('logs', '--tail', '50').stdout}")


@pytest.fixture(scope="session")
def stack() -> Iterator[None]:
    if shutil.which("docker") is None:
        pytest.skip("docker is not available")
    compose("down", "-v", "--remove-orphans")  # leftovers from an interrupted run
    compose("up", "-d", "--build", "--wait")
    wait_for_app()
    try:
        yield
    finally:
        if not os.environ.get("IT_KEEP_STACK"):
            compose("down", "-v", "--remove-orphans")


@pytest.fixture
def api(stack: None) -> Iterator[httpx2.Client]:
    with httpx2.Client(base_url=BASE_URL, timeout=30) as c:
        yield c


@pytest.fixture
def db(stack: None) -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        yield conn


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def unique_email() -> str:
    # The stack's database is shared by every test in the session.
    return f"it-{uuid.uuid4().hex[:12]}@example.com"


def register(api: httpx2.Client, email: str | None = None, password: str = "password123") -> str:
    r = api.post("/api/auth/register", json={"email": email or unique_email(), "password": password})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def create_check(api: httpx2.Client, headers: dict[str, str] | None = None, **kwargs: Any) -> str:
    data = {"checklist_code": kwargs.pop("checklist_code", "consort-2025")}
    if "text" in kwargs:
        data["text"] = kwargs.pop("text")
    r = api.post("/api/checks", data=data, headers=headers or {}, **kwargs)
    assert r.status_code == 202, r.text
    return r.json()["check_id"]


def wait_for_check(api: httpx2.Client, check_id: str, headers: dict[str, str] | None = None, timeout: float = 60) -> dict[str, Any]:
    """Poll until the check leaves the queued/parsing/checking states.

    Processing runs as a background task in the server process, so unlike the unit
    tests' TestClient, the check isn't finished when the POST returns.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = api.get(f"/api/checks/{check_id}", headers=headers or {})
        assert r.status_code == 200, r.text
        check = r.json()
        if check["status"] in ("done", "error"):
            return check
        time.sleep(0.25)
    raise TimeoutError(f"check {check_id} still {check['status']} after {timeout}s")
