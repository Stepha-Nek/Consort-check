import pytest
from fastapi.testclient import TestClient

from consort_check_backend.main import Settings, create_app


@pytest.fixture
def spa_client(tmp_path):
    (tmp_path / "_shell.html").write_text("<html>shell</html>")
    (tmp_path / "favicon.ico").write_bytes(b"icon")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("nope")
    app = create_app(Settings(cors_origins=[], stage_delay=0, seed=True, database_url="sqlite://", frontend_dir=str(tmp_path)))
    with TestClient(app) as c:
        yield c


def test_root_and_client_routes_get_the_shell(spa_client):
    for path in ["/", "/check", "/check/demo", "/no/such/page"]:
        r = spa_client.get(path)
        assert r.status_code == 200, path
        assert r.text == "<html>shell</html>"
        assert r.headers["cache-control"] == "no-cache"


def test_static_files_are_served(spa_client):
    assert spa_client.get("/favicon.ico").content == b"icon"
    r = spa_client.get("/assets/app-abc123.js")
    assert r.text == "console.log(1)"
    assert "immutable" in r.headers["cache-control"]


def test_api_still_works_and_unknown_api_paths_404(spa_client):
    assert spa_client.get("/api/checks/demo").json()["check_id"] == "demo"
    assert spa_client.get("/api/health").json() == {"status": "ok"}
    r = spa_client.get("/api/nope")
    assert r.status_code == 404
    assert r.headers["content-type"] == "application/json"
    assert spa_client.get("/docs").status_code == 200


def test_no_path_traversal(spa_client):
    r = spa_client.get("/..%2Fsecret.txt")
    assert "nope" not in r.text


def test_missing_build_fails_fast(tmp_path):
    with pytest.raises(RuntimeError, match="build the frontend"):
        create_app(Settings(cors_origins=[], database_url="sqlite://", frontend_dir=str(tmp_path)))
