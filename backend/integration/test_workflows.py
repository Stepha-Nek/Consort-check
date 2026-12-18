"""End-to-end user workflows over HTTP, with processing in the real server."""

import io
from concurrent.futures import ThreadPoolExecutor

import docx
from fpdf import FPDF
from pypdf import PdfReader

from .conftest import MANUSCRIPT, bearer, create_check, register, unique_email, wait_for_check

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _docx_bytes() -> bytes:
    d = docx.Document()
    for block in MANUSCRIPT.split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) == 1 and lines[0] in {"Abstract", "Introduction", "Methods", "Results", "Discussion", "Funding"}:
            d.add_heading(lines[0], level=1)
        else:
            for line in lines:
                d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pdf_bytes(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    pdf.multi_cell(0, 5, text)
    return bytes(pdf.output())


def test_full_journey(api, db):
    """Register, check a pasted manuscript, review it, export it and delete it."""
    email = unique_email()
    token = register(api, email)
    auth = bearer(token)
    assert api.get("/api/auth/me", headers=auth).json()["email"] == email

    cid = create_check(api, headers=auth, text=MANUSCRIPT)
    check = wait_for_check(api, cid, auth)
    assert check["status"] == "done", check["error"]
    assert check["summary"]["total"] == 16
    assert [c["check_id"] for c in api.get("/api/checks", headers=auth).json()] == [cid]

    doc = api.get(f"/api/checks/{cid}/document", headers=auth).json()
    assert doc["title"].startswith("Exercise therapy")

    item = check["results"][0]["item_id"]
    r = api.patch(f"/api/checks/{cid}/items/{item}", json={"user_override": "na", "user_location": "p.1"}, headers=auth)
    assert r.status_code == 200
    saved = api.get(f"/api/checks/{cid}", headers=auth).json()["results"][0]
    assert (saved["user_override"], saved["user_location"]) == ("na", "p.1")

    pdf = api.get(f"/api/checks/{cid}/export", params={"format": "pdf"}, headers=auth)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert "CONSORT" in "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    word = api.get(f"/api/checks/{cid}/export", params={"format": "docx"}, headers=auth)
    assert word.status_code == 200 and word.headers["content-type"] == DOCX_TYPE
    assert docx.Document(io.BytesIO(word.content)).paragraphs

    assert api.delete(f"/api/checks/{cid}", headers=auth).status_code == 204
    assert api.get(f"/api/checks/{cid}", headers=auth).status_code == 404
    assert db.execute("SELECT count(*) FROM checks WHERE check_id = %s", (cid,)).fetchone() == (0,)

    assert api.post("/api/auth/logout", headers=auth).status_code == 204
    assert api.get("/api/auth/me", headers=auth).status_code == 401


def test_docx_upload(api):
    cid = create_check(api, files={"file": ("trial.docx", _docx_bytes(), DOCX_TYPE)}, checklist_code="consort-2010")
    check = wait_for_check(api, cid)
    assert check["status"] == "done", check["error"]
    assert check["filename"] == "trial.docx"


def test_pdf_upload(api):
    cid = create_check(api, files={"file": ("trial.pdf", _pdf_bytes(MANUSCRIPT), "application/pdf")})
    check = wait_for_check(api, cid)
    assert check["status"] == "done", check["error"]


def test_unreadable_pdf_ends_in_error(api):
    cid = create_check(api, files={"file": ("scan.pdf", _pdf_bytes(" "), "application/pdf")})
    check = wait_for_check(api, cid)
    assert check["status"] == "error"
    assert "scanned PDF" in check["error"]
    assert api.get(f"/api/checks/{cid}/export", params={"format": "pdf"}).status_code == 409


def test_users_cannot_see_each_others_checks(api):
    alice, bob = bearer(register(api)), bearer(register(api))
    cid = create_check(api, headers=alice, text=MANUSCRIPT)
    wait_for_check(api, cid, alice)
    assert api.get(f"/api/checks/{cid}", headers=bob).status_code == 404
    assert api.delete(f"/api/checks/{cid}", headers=bob).status_code == 404
    assert api.get("/api/checks", headers=bob).json() == []
    assert api.get(f"/api/checks/{cid}").status_code == 401  # anonymous


def test_concurrent_checks_all_finish(api):
    auth = bearer(register(api))
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(lambda _: create_check(api, headers=auth, text=MANUSCRIPT), range(8)))
    assert all(wait_for_check(api, cid, auth)["status"] == "done" for cid in ids)
    assert sorted(c["check_id"] for c in api.get("/api/checks", headers=auth).json()) == sorted(ids)
