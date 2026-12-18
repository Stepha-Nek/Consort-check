"""The stack survives restarts: data is durable and the app reconnects."""

import time

import pytest

from .conftest import MANUSCRIPT, bearer, compose, create_check, register, wait_for_app, wait_for_check


def test_data_survives_app_restart(api, db):
    auth = bearer(register(api))
    cid = create_check(api, headers=auth, text=MANUSCRIPT)
    before = wait_for_check(api, cid, auth)

    compose("restart", "app")
    wait_for_app()

    assert api.get("/api/auth/me", headers=auth).status_code == 200  # the session token still works
    assert api.get(f"/api/checks/{cid}", headers=auth).json() == before
    # Seeding on startup again didn't duplicate the demo data.
    assert db.execute("SELECT count(*) FROM users WHERE email = 'demo@example.com'").fetchone() == (1,)


def test_app_reconnects_after_database_restart(api):
    auth = bearer(register(api))

    compose("restart", "db")
    compose("up", "-d", "--wait", "db")

    # Pooled connections died with the old server; pool_pre_ping replaces them.
    deadline = time.monotonic() + 30
    while (r := api.get("/api/auth/me", headers=auth)).status_code != 200 and time.monotonic() < deadline:
        time.sleep(0.5)
    assert r.status_code == 200, r.text
    cid = create_check(api, headers=auth, text=MANUSCRIPT)
    assert wait_for_check(api, cid, auth)["status"] == "done"


@pytest.mark.parametrize("service", ["db", "app"])
def test_data_survives_full_recreate(api, service):
    """`docker compose down` (without -v) then `up` keeps everything: the data is on the volume."""
    auth = bearer(register(api))
    cid = create_check(api, headers=auth, text=MANUSCRIPT)
    wait_for_check(api, cid, auth)

    compose("rm", "-sf", service)
    compose("up", "-d", "--wait")
    wait_for_app()

    assert api.get(f"/api/checks/{cid}", headers=auth).json()["status"] == "done"
