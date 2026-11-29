"""Turning an upload into a parsed document and checklist results.

Parsing handles pasted text, DOCX and PDF. The checker is a keyword heuristic:
it is a stand-in for a real (e.g. LLM-based) checker, but it produces results
in the right shape with real evidence offsets so the frontend works end to end.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .models import (
    CheckDocument,
    ChecklistCode,
    DocumentSection,
    DocumentSectionKind,
    Evidence,
    ItemResult,
    Paragraph,
)
from .seed import DEFS, TOPICS, item_id

if TYPE_CHECKING:
    from .store import Store

MIN_TEXT_CHARS = 200


class ProcessingError(Exception):
    """Raised with a user-facing message when a manuscript can't be processed."""


@dataclass
class Block:
    text: str
    page: int | None = None
    is_heading: bool = False


# ---------- Parsing ----------

_HEADINGS: dict[str, DocumentSectionKind] = {
    "abstract": "abstract",
    "summary": "abstract",
    "introduction": "introduction",
    "background": "introduction",
    "methods": "methods",
    "method": "methods",
    "materials and methods": "methods",
    "methods and materials": "methods",
    "patients and methods": "methods",
    "results": "results",
    "discussion": "discussion",
    "conclusion": "discussion",
    "conclusions": "discussion",
    "declarations": "declarations",
    "funding": "declarations",
    "acknowledgements": "declarations",
    "acknowledgments": "declarations",
    "competing interests": "declarations",
    "conflicts of interest": "declarations",
    "trial registration": "declarations",
    "data sharing": "declarations",
    "data availability": "declarations",
    "references": "other",
}

_ABSTRACT_SUBHEADINGS = {"background", "methods", "method", "results", "conclusion", "conclusions"}

_NUMBERING = re.compile(r"^\s*(\d+(\.\d+)*\.?|[ivx]+\.)\s+", re.IGNORECASE)


def _heading_kind(text: str) -> DocumentSectionKind | None:
    t = _NUMBERING.sub("", text).strip().rstrip(":").lower()
    return _HEADINGS.get(t)


def _looks_like_subheading(text: str) -> bool:
    t = text.strip()
    return 0 < len(t) <= 60 and not t.endswith((".", ",", ";")) and len(t.split()) <= 7


def _blocks_from_plain_text(text: str, page: int | None = None) -> list[Block]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if re.search(r"\n\s*\n", text):
        chunks = re.split(r"\n\s*\n", text)
        blocks = []
        for chunk in chunks:
            lines = [ln.strip() for ln in chunk.split("\n") if ln.strip()]
            # A heading on its own line directly above a paragraph.
            if len(lines) > 1 and _looks_like_subheading(lines[0]) and not lines[0].endswith(":"):
                blocks.append(Block(lines[0], page))
                lines = lines[1:]
            if lines:
                blocks.append(Block(" ".join(lines), page))
        return blocks
    # No blank lines: treat each line as its own paragraph.
    return [Block(ln.strip(), page) for ln in text.split("\n") if ln.strip()]


def _blocks_from_pdf_page(text: str, page: int) -> list[Block]:
    """PDF text is hard-wrapped: merge lines until one ends a sentence."""
    if re.search(r"\n\s*\n", text):
        return _blocks_from_plain_text(text, page)
    blocks: list[Block] = []
    buf: list[str] = []
    for line in (ln.strip() for ln in text.split("\n")):
        if not line:
            continue
        if not buf and (_heading_kind(line) or (_looks_like_subheading(line) and len(line) < 40)):
            blocks.append(Block(line, page))
            continue
        buf.append(line)
        if line.endswith((".", ":", "?", "!")):
            blocks.append(Block(" ".join(buf), page))
            buf = []
    if buf:
        blocks.append(Block(" ".join(buf), page))
    return blocks


def extract_blocks_from_docx(data: bytes) -> list[Block]:
    import docx  # python-docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ProcessingError("Could not read this DOCX file. Is it a valid Word document?") from exc
    blocks = []
    for p in d.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        style = (p.style.name if p.style is not None else "") or ""
        blocks.append(Block(text, None, style.startswith(("Heading", "Title"))))
    return blocks


def extract_blocks_from_pdf(data: bytes) -> list[Block]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:
        raise ProcessingError("Could not read this PDF file. Is it a valid PDF?") from exc
    if sum(len(p.strip()) for p in pages) < MIN_TEXT_CHARS:
        raise ProcessingError("Could not extract text — is this a scanned PDF?")
    blocks: list[Block] = []
    for i, text in enumerate(pages, start=1):
        blocks.extend(_blocks_from_pdf_page(text, i))
    return blocks


def build_document(blocks: list[Block]) -> CheckDocument:
    """Group blocks into sections, assigning ids and character offsets."""
    blocks = [b for b in blocks if b.text.strip()]
    if sum(len(b.text) for b in blocks) < MIN_TEXT_CHARS:
        raise ProcessingError("The text is too short to check. Provide the full manuscript.")

    sections: list[DocumentSection] = []
    title = blocks[0].text.strip()
    sections.append(DocumentSection(id="s1", kind="title", heading="Title", paragraphs=[]))
    current = sections[0]
    subheading: str | None = None
    abstract_seen: set[str] = set()
    offset = 0
    pcount = 0

    def add_paragraph(text: str, page: int | None) -> None:
        nonlocal offset, pcount
        pcount += 1
        current.paragraphs.append(
            Paragraph(id=f"p{pcount}", text=text, page=page, start=offset, end=offset + len(text), subheading=subheading)
        )
        offset += len(text) + 2

    add_paragraph(title, blocks[0].page)
    # Anything before the first recognised heading that isn't the title goes to "other".
    current = DocumentSection(id="s2", kind="other", heading="Front matter", paragraphs=[])
    sections.append(current)

    for b in blocks[1:]:
        text = b.text.strip()
        kind = _heading_kind(text)
        # Structured abstracts reuse main headings ("Methods", "Results") as subheadings.
        # The first use inside the abstract is a subheading; a repeat starts the body.
        label = _NUMBERING.sub("", text).rstrip(":").strip().lower()
        if kind is not None and current.kind == "abstract" and label in _ABSTRACT_SUBHEADINGS - abstract_seen:
            abstract_seen.add(label)
            subheading = text.rstrip(":")
            continue
        if kind is not None:
            current = DocumentSection(
                id=f"s{len(sections) + 1}", kind=kind, heading=_NUMBERING.sub("", text).rstrip(":").strip(), paragraphs=[]
            )
            sections.append(current)
            subheading = None
            continue
        if b.is_heading or _looks_like_subheading(text):
            subheading = text.rstrip(":")
            continue
        m = re.match(r"^([A-Z][A-Za-z ]{2,30}):\s", text)  # e.g. "Methods: In this trial…"
        if m and current.kind == "abstract":
            subheading = m.group(1)
        add_paragraph(text, b.page)

    return CheckDocument(title=title, sections=[s for s in sections if s.paragraphs])


def parse_text(text: str) -> CheckDocument:
    return build_document(_blocks_from_plain_text(text))


def parse_upload(filename: str, data: bytes) -> CheckDocument:
    name = filename.lower()
    if name.endswith(".docx"):
        return build_document(extract_blocks_from_docx(data))
    if name.endswith(".pdf"):
        return build_document(extract_blocks_from_pdf(data))
    raise ProcessingError("Only PDF and DOCX files are supported.")


# ---------- Checking ----------

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"(])")
_NO_BLINDING = re.compile(r"\b(open[- ]label|unblinded|not blinded|could not be blinded|no blinding)\b", re.IGNORECASE)


def _sentences(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return [(s, e) for s, e in spans if e > s]


def check_document(code: ChecklistCode, doc: CheckDocument) -> list[ItemResult]:
    title_paras = [p for s in doc.sections if s.kind == "title" for p in s.paragraphs]
    body_paras = [p for s in doc.sections if s.kind != "title" for p in s.paragraphs]
    abstract_paras = [p for s in doc.sections if s.kind == "abstract" for p in s.paragraphs]
    full_text = "\n".join(p.text for s in doc.sections for p in s.paragraphs)

    results = []
    for number, section, _text, _guidance, allows_na, topic_key in DEFS[code]:
        topic = TOPICS[topic_key]
        if topic_key == "title":
            paras = title_paras
        elif topic_key == "abstract":
            paras = abstract_paras
        else:
            paras = body_paras

        patterns = [re.compile(r"\b" + re.escape(kw), re.IGNORECASE) for kw in topic.keywords]
        evidence: list[Evidence] = []
        matched: set[int] = set()
        for p in paras:
            for start, end in _sentences(p.text):
                sentence = p.text[start:end]
                hits = {i for i, pat in enumerate(patterns) if pat.search(sentence)}
                if hits:
                    matched |= hits
                    if len(evidence) < 2:
                        evidence.append(Evidence(paragraph_id=p.id, start=start, end=end, quote=sentence))

        if topic_key == "abstract" and abstract_paras and not evidence:
            p = abstract_paras[0]
            s, e = _sentences(p.text)[0]
            evidence.append(Evidence(paragraph_id=p.id, start=s, end=e, quote=p.text[s:e]))
            matched.add(0)

        if evidence:
            strong = len(matched) >= 2 or topic_key in ("title", "abstract")
            status = "reported" if strong else "possible"
            rationale = (
                f"Found text that appears to address {topic.looked_for}."
                if strong
                else f"Found a possible mention of {topic.looked_for}. Check it covers everything the item asks for."
            )
            suggestion = None if strong else topic.advice
            confidence = 0.75 if strong else 0.55
        elif allows_na and _NO_BLINDING.search(full_text):
            status, evidence = "na", []
            rationale = "The manuscript indicates there was no blinding, so this item may not apply."
            suggestion, confidence = None, 0.6
        else:
            status = "not_found"
            rationale = f"Looked for {topic.looked_for}. None was found."
            suggestion, confidence = topic.advice, 0.7

        results.append(
            ItemResult(
                item_id=item_id(code, number), number=number, section_code=section, status=status,
                evidence=evidence, rationale=rationale, suggestion=suggestion, confidence=confidence,
                user_override=None, user_location=None,
            )
        )
    return results


# ---------- Background job ----------


def run_check(
    store: Store,
    check_id: str,
    *,
    text: str | None = None,
    filename: str | None = None,
    data: bytes | None = None,
    stage_delay: float = 0.0,
) -> None:
    """Move a queued check through parsing → checking → done (or error).

    Stops quietly if the check is deleted while running. `stage_delay` adds a
    pause per stage so the frontend's progress view is visible in development.
    """
    import time

    from .store import summarise

    def pause() -> None:
        if stage_delay:
            time.sleep(stage_delay)

    pause()
    sc = store.update_check(check_id, status="parsing")
    if sc is None:
        return
    try:
        doc = parse_text(text) if text is not None else parse_upload(filename or "", data or b"")
    except ProcessingError as exc:
        store.update_check(check_id, status="error", error=str(exc))
        return
    except Exception:  # noqa: BLE001 - never leave a check stuck in "parsing"
        store.update_check(check_id, status="error", error="Something went wrong while reading this manuscript.")
        return

    pause()
    if store.update_check(check_id, status="checking", document=doc) is None:
        return
    results = check_document(sc.check.checklist_code, doc)
    pause()
    store.update_check(check_id, results=results, summary=summarise(results), status="done")
