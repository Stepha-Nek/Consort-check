from fastapi.testclient import TestClient

from consort_check_backend.main import Settings, create_app
from consort_check_backend.store import DEMO_EMAIL, DEMO_PASSWORD

from consort_check_backend.db import normalize_url

from .conftest import MANUSCRIPT, TEST_DATABASE_URL, bearer, fresh_database_url


def _app(url: str):
    return create_app(Settings(cors_origins=[], stage_delay=0, seed=True, database_url=url))


def test_data_survives_restart(tmp_path):
    url = fresh_database_url() if TEST_DATABASE_URL else f"sqlite:///{tmp_path / 'test.db'}"

    with TestClient(_app(url)) as c:
        token = c.post("/api/auth/register", json={"email": "p@example.com", "password": "password123"}).json()["access_token"]
        cid = c.post("/api/checks", data={"checklist_code": "consort-2025", "text": MANUSCRIPT}, headers=bearer(token)).json()["check_id"]
        c.patch(f"/api/checks/{cid}/items/consort-2025-1", json={"user_override": "na", "user_location": "p.1"})
        before = c.get(f"/api/checks/{cid}", headers=bearer(token)).json()
        assert before["status"] == "done"

    # A new app on the same database: user, token, check and edits are all still there,
    # and seeding again doesn't fail or duplicate the demo data.
    with TestClient(_app(url)) as c:
        assert c.get("/api/auth/me", headers=bearer(token)).json()["email"] == "p@example.com"
        after = c.get(f"/api/checks/{cid}", headers=bearer(token)).json()
        assert after == before
        assert c.get(f"/api/checks/{cid}/document", headers=bearer(token)).status_code == 200
        r = c.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
        assert r.status_code == 200
        assert [x["check_id"] for x in c.get("/api/checks", headers=bearer(r.json()["access_token"])).json()] == ["demo-private"]


def test_datetimes_are_timezone_aware(store):
    sc = store.get_check("demo")
    assert sc.check.created_at.tzinfo is not None
    assert sc.check.delete_after.tzinfo is not None


def test_postgres_urls_use_psycopg():
    for url in ("postgresql://u:p@h/db", "postgres://u:p@h/db"):
        assert normalize_url(url).drivername == "postgresql+psycopg"
    assert normalize_url("postgresql+psycopg2://u:p@h/db").drivername == "postgresql+psycopg2"
    assert normalize_url("sqlite:///x.db").drivername == "sqlite"
