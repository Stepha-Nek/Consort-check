import itertools

import pytest

from consort_check_backend.processing import ProcessingError, check_document, parse_text
from consort_check_backend.seed import build_demo_document, build_demo_results
from consort_check_backend.store import summarise

from .conftest import MANUSCRIPT


def test_parse_text_offsets_are_contiguous():
    doc = parse_text(MANUSCRIPT)
    paras = [p for s in doc.sections for p in s.paragraphs]
    assert paras[0].start == 0
    for a, b in itertools.pairwise(paras):
        assert a.end == a.start + len(a.text)
        assert b.start == a.end + 2
    assert len({p.id for p in paras}) == len(paras)


def test_parse_text_without_blank_lines():
    text = "\n".join(["A randomised trial of things"] + [f"Sentence number {i} about the trial methods." for i in range(10)])
    doc = parse_text(text)
    assert doc.title == "A randomised trial of things"
    assert sum(len(s.paragraphs) for s in doc.sections) == 11


def test_parse_text_too_short():
    with pytest.raises(ProcessingError):
        parse_text("tiny")


def test_numbered_headings():
    text = MANUSCRIPT.replace("\nIntroduction\n", "\n1. Introduction\n").replace("\nDiscussion\n", "\n4 Discussion\n")
    kinds = [s.kind for s in parse_text(text).sections]
    assert "introduction" in kinds and "discussion" in kinds


def test_keyword_matching_uses_word_boundaries():
    # "pharmacist" must not count as a mention of harms.
    text = MANUSCRIPT.replace("Adverse events were rare and similar between groups.", "A pharmacist reviewed medicines.")
    results = {r.number: r for r in check_document("consort-2025", parse_text(text))}
    assert results["26"].status == "not_found"
    assert results["26"].suggestion


def test_demo_results_match_frontend_mock():
    doc = build_demo_document()
    s = summarise(build_demo_results("consort-2010", doc))
    assert s.total == 15
    assert (s.reported, s.possible, s.not_found, s.na) == (8, 3, 3, 1)


def test_summary_counts_overrides():
    results = build_demo_results("consort-2025", build_demo_document())
    results[0].user_override = "na"
    s = summarise(results)
    assert s.na == 2 and s.reported == 8
