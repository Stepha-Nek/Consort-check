"""Render a finished check as a pre-filled checklist (DOCX or PDF)."""

from __future__ import annotations

import io

from .models import Check, Checklist, ItemResult

STATUS_LABELS = {"reported": "Reported", "possible": "Possibly reported", "not_found": "Not found", "na": "Not applicable"}

HEADERS = ("Item", "Checklist item", "Status", "Reported on / suggestion")


def _location(r: ItemResult) -> str:
    if r.user_location:
        return r.user_location
    if r.evidence:
        return f"“{r.evidence[0].quote}”"
    return r.suggestion or ""


def _rows(check: Check, checklist: Checklist) -> list[tuple[str, list[tuple[str, str, str, str]]]]:
    results = {r.item_id: r for r in check.results}
    out = []
    for section in checklist.sections:
        rows = []
        for item in section.items:
            r = results.get(item.id)
            if r is None:
                continue
            status = STATUS_LABELS[r.user_override or r.status]
            rows.append((item.number, item.text, status, _location(r)))
        out.append((section.title, rows))
    return out


def build_docx(check: Check, checklist: Checklist) -> bytes:
    import docx
    from docx.shared import Pt

    d = docx.Document()
    d.add_heading(f"{checklist.name} checklist", level=1)
    d.add_paragraph(f"Manuscript: {check.filename}")
    if check.summary:
        s = check.summary
        d.add_paragraph(
            f"Summary: {s.reported} reported, {s.possible} possibly reported, "
            f"{s.not_found} not found, {s.na} not applicable (of {s.total})."
        )
    table = d.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, HEADERS, strict=True):
        cell.text = text
        cell.paragraphs[0].runs[0].bold = True
    for title, rows in _rows(check, checklist):
        sec = table.add_row().cells
        merged = sec[0].merge(sec[3])
        merged.text = title
        merged.paragraphs[0].runs[0].bold = True
        for row in rows:
            for cell, text in zip(table.add_row().cells, row, strict=True):
                cell.text = text
                for p in cell.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(9)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


_PDF_REPLACEMENTS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "…": "..."})


def _latin1(text: str) -> str:
    """fpdf2's built-in fonts are Latin-1 only."""
    return text.translate(_PDF_REPLACEMENTS).encode("latin-1", "replace").decode("latin-1")


def build_pdf(check: Check, checklist: Checklist) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(orientation="L", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _latin1(f"{checklist.name} checklist"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 6, _latin1(f"Manuscript: {check.filename}"), new_x="LMARGIN", new_y="NEXT")
    if check.summary:
        s = check.summary
        pdf.cell(0, 6, f"Summary: {s.reported} reported, {s.possible} possibly reported, "
                       f"{s.not_found} not found, {s.na} not applicable (of {s.total}).", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", size=8)
    with pdf.table(col_widths=(12, 90, 28, 140), text_align="LEFT", line_height=4.5) as table:
        table.row(HEADERS)
        for title, rows in _rows(check, checklist):
            r = table.row()
            r.cell(_latin1(title), colspan=4)
            for row in rows:
                table.row([_latin1(c) for c in row])
    return bytes(pdf.output())
