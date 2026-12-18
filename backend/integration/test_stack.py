"""The stack is wired up correctly: both services run, the app serves the
frontend and API, and it really stores data in the compose Postgres."""

from .conftest import compose, register, unique_email


def test_services_are_healthy(stack):
    status = compose("ps", "--format", "{{.Service}} {{.Health}}").stdout.split("\n")
    assert sorted(line for line in status if line) == ["app healthy", "db healthy"]


def test_health_endpoint(api):
    assert api.get("/api/health").json() == {"status": "ok"}


def test_frontend_is_served(api):
    r = api.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_spa_deep_link_serves_the_app(api):
    # Client-side routes must fall back to the SPA shell, not 404.
    r = api.get("/checks/some-id")
    assert r.status_code == 200
    assert r.text == api.get("/").text


def test_unknown_api_route_is_json_404(api):
    r = api.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


def test_openapi_docs(api):
    assert api.get("/docs").status_code == 200
    assert "/api/checks" in api.get("/openapi.json").json()["paths"]


def test_app_uses_postgres(api, db):
    # A new user shows up in the compose Postgres: the app isn't on SQLite.
    email = unique_email()
    register(api, email)
    row = db.execute("SELECT email FROM users WHERE email = %s", (email,)).fetchone()
    assert row == (email,)


def test_schema_and_seed_data(db):
    tables = {r[0] for r in db.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert {"users", "tokens", "checks"} <= tables
    assert db.execute("SELECT count(*) FROM users WHERE email = 'demo@example.com'").fetchone() == (1,)
