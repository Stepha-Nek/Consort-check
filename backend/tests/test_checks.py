import io
from datetime import datetime, timedelta

import docx
import pytest
from fpdf import FPDF
from pypdf import PdfReader

from consort_check_backend.db import CheckRow
from consort_check_backend.routers.checks import MAX_UPLOAD_BYTES
from consort_check_backend.store import now

from .conftest import MANUSCRIPT, bearer


def create_text(client, text=MANUSCRIPT, code="consort-2025", headers=None):
    r = client.post("/api/checks", data={"checklist_code": code, "text": text}, headers=headers or {})
    assert r.status_code == 202, r.text
    return r.json()["check_id"]


# ---------- seeded data ----------


def test_seeded_demo_check(client):
    r = client.get("/api/checks/demo")
    assert r.status_code == 200
    c = r.json()
    assert c["status"] == "done"
    assert c["filename"] == "telephone-coaching-rct.docx"
    assert c["summary"] == {"reported": 9, "possible": 2, "not_found": 4, "na": 1, "total": 16}
    assert len(c["results"]) == 16


def test_seeded_evidence_offsets_match_document(client):
    doc = client.get("/api/checks/demo/document").json()
    paras = {p["id"]: p["text"] for s in doc["sections"] for p in s["paragraphs"]}
    for r in client.get("/api/checks/demo").json()["results"]:
        for e in r["evidence"]:
            assert paras[e["paragraph_id"]][e["start"]:e["end"]] == e["quote"]


def test_seeded_error_check(client):
    c = client.get("/api/checks/demo-error").json()
    assert c["status"] == "error"
    assert c["summary"] is None
    assert "scanned" in c["error"]


# ---------- create + process ----------


def test_create_from_text_runs_to_done(client):
    cid = create_text(client)
    c = client.get(f"/api/checks/{cid}").json()
    assert c["status"] == "done"
    assert c["filename"] == "pasted-text.txt"
    assert c["summary"]["total"] == 16
    by_num = {r["number"]: r for r in c["results"]}
    assert by_num["1a"]["status"] == "reported"
    assert by_num["4"]["status"] == "not_found"  # no data sharing statement
    assert by_num["20b"]["status"] == "na"  # open-label
    assert by_num["26"]["status"] != "not_found"  # adverse events mentioned


def test_created_check_dates(client):
    c = client.get(f"/api/checks/{create_text(client)}").json()
    created = datetime.fromisoformat(c["created_at"])
    assert datetime.fromisoformat(c["delete_after"]) - created == timedelta(hours=24)


def test_text_document_and_evidence_offsets(client):
    cid = create_text(client)
    doc = client.get(f"/api/checks/{cid}/document").json()
    assert doc["title"].startswith("Exercise therapy")
    kinds = [s["kind"] for s in doc["sections"]]
    assert kinds == ["title", "abstract", "introduction", "methods", "results", "discussion", "declarations"]
    abstract = doc["sections"][1]["paragraphs"]
    assert [p["subheading"] for p in abstract] == ["Background", "Methods"]
    methods = doc["sections"][3]["paragraphs"]
    assert methods[0]["subheading"] == "Trial design"
    paras = {p["id"]: p["text"] for s in doc["sections"] for p in s["paragraphs"]}
    for r in client.get(f"/api/checks/{cid}").json()["results"]:
        for e in r["evidence"]:
            assert paras[e["paragraph_id"]][e["start"]:e["end"]] == e["quote"]


def test_short_text_becomes_error_status(client):
    cid = create_text(client, text="Too short.")
    c = client.get(f"/api/checks/{cid}").json()
    assert c["status"] == "error"
    assert "too short" in c["error"]
    assert c["summary"] is None


def _docx_bytes() -> bytes:
    d = docx.Document()
    for block in MANUSCRIPT.split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) == 1 and lines[0] in {"Abstract", "Introduction", "Methods", "Results", "Discussion", "Funding"}:
            d.add_heading(lines[0], level=1)
        else:
            for ln in lines:
                d.add_paragraph(ln)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pdf_bytes(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    pdf.multi_cell(0, 5, text)
    return bytes(pdf.output())


def test_create_from_docx(client):
    files = {"file": ("trial.docx", _docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    r = client.post("/api/checks", data={"checklist_code": "consort-2010"}, files=files)
    assert r.status_code == 202
    c = client.get(f"/api/checks/{r.json()['check_id']}").json()
    assert c["status"] == "done", c["error"]
    assert c["filename"] == "trial.docx"
    assert c["summary"]["total"] == 15


def test_create_from_pdf(client):
    files = {"file": ("trial.pdf", _pdf_bytes(MANUSCRIPT), "application/pdf")}
    r = client.post("/api/checks", data={"checklist_code": "consort-2025"}, files=files)
    c = client.get(f"/api/checks/{r.json()['check_id']}").json()
    assert c["status"] == "done", c["error"]
    doc = client.get(f"/api/checks/{c['check_id']}/document").json()
    assert all(p["page"] == 1 for s in doc["sections"] for p in s["paragraphs"])


def test_pdf_without_text_is_error(client):
    files = {"file": ("scan.pdf", _pdf_bytes(" "), "application/pdf")}
    r = client.post("/api/checks", data={"checklist_code": "consort-2025"}, files=files)
    c = client.get(f"/api/checks/{r.json()['check_id']}").json()
    assert c["status"] == "error"
    assert c["error"] == "Could not extract text — is this a scanned PDF?"


def test_corrupt_docx_is_error(client):
    files = {"file": ("bad.docx", b"not a zip", "application/octet-stream")}
    r = client.post("/api/checks", data={"checklist_code": "consort-2025"}, files=files)
    c = client.get(f"/api/checks/{r.json()['check_id']}").json()
    assert c["status"] == "error"
    assert "DOCX" in c["error"]


@pytest.mark.parametrize(
    "data,files,code",
    [
        ({"checklist_code": "consort-2025"}, None, 400),  # neither
        ({"checklist_code": "consort-2025", "text": MANUSCRIPT}, {"file": ("a.pdf", b"%PDF", "application/pdf")}, 400),  # both
        ({"checklist_code": "consort-2025"}, {"file": ("a.txt", b"hello", "text/plain")}, 415),
        ({"checklist_code": "consort-2025"}, {"file": ("a.pdf", b"", "application/pdf")}, 400),
        ({"checklist_code": "nope", "text": MANUSCRIPT}, None, 422),
        ({"text": MANUSCRIPT}, None, 422),
    ],
)
def test_create_validation(client, data, files, code):
    r = client.post("/api/checks", data=data, files=files)
    assert r.status_code == code
    assert isinstance(r.json()["detail"], str)


def test_upload_too_large(client):
    files = {"file": ("big.pdf", b"0" * (MAX_UPLOAD_BYTES + 1), "application/pdf")}
    r = client.post("/api/checks", data={"checklist_code": "consort-2025"}, files=files)
    assert r.status_code == 413


def test_status_progresses_through_stages(client, store, monkeypatch):
    """The background job moves queued → parsing → checking → done."""
    seen = []
    real_update = store.update_check

    def spy(check_id, **changes):
        if "status" in changes:
            seen.append(changes["status"])
        return real_update(check_id, **changes)

    monkeypatch.setattr(store, "update_check", spy)
    create_text(client)
    assert seen == ["parsing", "checking", "done"]


# ---------- get / 404 / delete ----------


def test_unknown_check_404(client):
    for path in ["", "/document", "/export?format=pdf"]:
        r = client.get(f"/api/checks/missing{path}")
        assert r.status_code == 404
        assert r.json()["detail"] == "This check was not found. It may have been deleted."


def test_delete_check(client):
    cid = create_text(client)
    assert client.delete(f"/api/checks/{cid}").status_code == 204
    assert client.get(f"/api/checks/{cid}").status_code == 404
    assert client.get(f"/api/checks/{cid}/document").status_code == 404
    assert client.delete(f"/api/checks/{cid}").status_code == 404


def test_expired_checks_are_purged(client, store):
    cid = create_text(client)
    store.update_check(cid, delete_after=now() - timedelta(seconds=1))
    assert client.get(f"/api/checks/{cid}").status_code == 404
    with store.session() as s:
        assert s.get(CheckRow, cid) is None


def test_document_of_error_check(client):
    assert client.get("/api/checks/demo-error/document").status_code == 404


def test_document_while_processing_is_409(client, store):
    sc = store.create_check("consort-2025", "x.pdf", None)
    assert client.get(f"/api/checks/{sc.check.check_id}/document").status_code == 409


# ---------- patch ----------


def test_patch_item_updates_summary(client):
    before = client.get("/api/checks/demo").json()["summary"]
    r = client.patch(
        "/api/checks/demo/items/consort-2025-4",
        json={"user_override": "reported", "user_location": "  Declarations, p.12  "},
    )
    assert r.status_code == 200
    item = r.json()
    assert item["user_override"] == "reported"
    assert item["user_location"] == "Declarations, p.12"
    assert item["status"] == "not_found"  # original status kept
    after = client.get("/api/checks/demo").json()["summary"]
    assert after["reported"] == before["reported"] + 1
    assert after["not_found"] == before["not_found"] - 1


def test_patch_item_clear(client):
    client.patch("/api/checks/demo/items/consort-2025-4", json={"user_override": "na", "user_location": "x"})
    r = client.patch("/api/checks/demo/items/consort-2025-4", json={"user_override": None, "user_location": None})
    assert r.json()["user_override"] is None
    assert r.json()["user_location"] is None
    assert client.get("/api/checks/demo").json()["summary"]["not_found"] == 4


@pytest.mark.parametrize(
    "body",
    [
        {"user_override": "possible", "user_location": None},  # not an allowed override
        {"user_override": None},  # both fields are required
        {"user_location": None},
        {"user_override": None, "user_location": None, "extra": 1},
    ],
)
def test_patch_item_validation(client, body):
    r = client.patch("/api/checks/demo/items/consort-2025-4", json=body)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)


def test_patch_unknown_item(client):
    r = client.patch("/api/checks/demo/items/nope", json={"user_override": None, "user_location": None})
    assert r.status_code == 404


# ---------- export ----------


def test_export_docx(client):
    client.patch("/api/checks/demo/items/consort-2025-4", json={"user_override": "reported", "user_location": "Page 12"})
    r = client.get("/api/checks/demo/export?format=docx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert r.headers["content-disposition"] == 'attachment; filename="consort-check-demo.docx"'
    d = docx.Document(io.BytesIO(r.content))
    cells = [c.text for row in d.tables[0].rows for c in row.cells]
    assert "Page 12" in cells
    assert "Not found" in cells


def test_export_pdf(client):
    r = client.get("/api/checks/demo/export?format=pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "CONSORT 2025 checklist" in text


def test_export_requires_format(client):
    assert client.get("/api/checks/demo/export").status_code == 422
    assert client.get("/api/checks/demo/export?format=txt").status_code == 422


def test_export_not_done_is_409(client):
    assert client.get("/api/checks/demo-error/export?format=pdf").status_code == 409


# ---------- ownership ----------


def test_signed_in_check_is_private(client, demo_token):
    cid = create_text(client, headers=bearer(demo_token))
    # owner can do everything
    assert client.get(f"/api/checks/{cid}", headers=bearer(demo_token)).status_code == 200
    assert client.get(f"/api/checks/{cid}/document", headers=bearer(demo_token)).status_code == 200
    # anonymous gets 401 on every check endpoint
    assert client.get(f"/api/checks/{cid}").status_code == 401
    assert client.get(f"/api/checks/{cid}/document").status_code == 401
    assert client.get(f"/api/checks/{cid}/export?format=pdf").status_code == 401
    body = {"user_override": None, "user_location": None}
    assert client.patch(f"/api/checks/{cid}/items/consort-2025-1a", json=body).status_code == 401
    assert client.delete(f"/api/checks/{cid}").status_code == 401
    # another user gets 404, so existence isn't revealed
    other = client.post("/api/auth/register", json={"email": "o@example.com", "password": "other-pass"}).json()
    assert client.get(f"/api/checks/{cid}", headers=bearer(other["access_token"])).status_code == 404
    assert client.delete(f"/api/checks/{cid}", headers=bearer(other["access_token"])).status_code == 404
    assert client.delete(f"/api/checks/{cid}", headers=bearer(demo_token)).status_code == 204


def test_seeded_private_check(client, demo_token):
    assert client.get("/api/checks/demo-private").status_code == 401
    c = client.get("/api/checks/demo-private", headers=bearer(demo_token)).json()
    assert c["status"] == "done"
    assert c["summary"]["total"] == 15


def test_list_my_checks(client, demo_token):
    assert client.get("/api/checks").status_code == 401
    cid = create_text(client, headers=bearer(demo_token))
    create_text(client)  # anonymous — not listed
    r = client.get("/api/checks", headers=bearer(demo_token))
    assert r.status_code == 200
    ids = [c["check_id"] for c in r.json()]
    assert ids == [cid, "demo-private"]
    assert set(r.json()[0]) == {"check_id", "checklist_code", "filename", "status", "created_at", "delete_after"}
