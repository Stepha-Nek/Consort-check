def test_list_checklists(client):
    r = client.get("/api/checklists")
    assert r.status_code == 200
    assert [c["code"] for c in r.json()] == ["consort-2025", "consort-2010"]
    assert r.json()[0] == {"code": "consort-2025", "name": "CONSORT 2025", "published_year": 2025}


def test_get_checklist(client):
    r = client.get("/api/checklists/consort-2025")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "CONSORT 2025"
    codes = [s["code"] for s in body["sections"]]
    assert codes == ["title_abstract", "open_science", "methods", "results"]
    item = body["sections"][1]["items"][3]
    assert item["id"] == "consort-2025-5a"
    assert set(item) == {"id", "number", "text", "guidance", "allows_na"}


def test_unknown_checklist(client):
    r = client.get("/api/checklists/consort-1999")
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)


def test_cors_exposes_content_disposition(client):
    r = client.get("/api/checklists", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "Content-Disposition" in r.headers["access-control-expose-headers"]
