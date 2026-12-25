from pathlib import Path

import pymupdf
import pytest
from docx import Document

from claimscope.ingestion import load_documents
from claimscope.matching import extract_claims, match
from claimscope.verification import normalized_text, validate


def test_ingestion_formats(tmp_path: Path):
    txt = tmp_path / "notes.txt"
    txt.write_text("Capacity: 10 seats\n\nDate: 1 May 2025", encoding="utf-8")
    docx = tmp_path / "notes.docx"
    document = Document()
    document.add_paragraph("Capacity: 10 seats")
    document.add_table(rows=1, cols=2).cell(0, 0).text = "A"
    document.save(docx)
    pdf = tmp_path / "notes.pdf"
    with pymupdf.open() as document_pdf:
        page = document_pdf.new_page()
        page.insert_text((72, 72), "Capacity: 10 seats")
        document_pdf.save(pdf)
    docs = load_documents([str(txt), str(docx), str(pdf)])
    assert [s["ref"] for s in docs[0]["sections"]] == ["paragraph:1", "paragraph:2"]
    assert docs[1]["sections"][1]["ref"] == "table:1:row:1"
    assert docs[2]["sections"][0]["ref"] == "page:1"


def test_duplicate_and_unsupported(tmp_path: Path):
    with pytest.raises(ValueError, match="unique"):
        load_documents(["a.txt", "other/A.txt"])
    file = tmp_path / "file.csv"
    file.write_text("x")
    with pytest.raises(ValueError, match="Unsupported"):
        load_documents([str(file)])


def test_matching_and_provenance():
    docs = [
        {"id": "a", "sections": [{"ref": "p", "text": "Capacity: 10 seats"}]},
        {"id": "b", "sections": [{"ref": "p", "text": "Capacity: 12 seats"}]},
    ]
    claims = [claim for doc in docs for claim in extract_claims(doc)]
    pairs = match(claims + claims)
    assert len(pairs) == 1
    left, right = pairs[0]
    finding = {"left": left, "right": right, "label": "CONTRADICTION", "reason": "Different seats"}
    assert validate(finding, docs) == []
    finding["right"] = {**right, "quote": "Capacity: 100 seats"}
    assert "right: quote is not present at reference" in validate(finding, docs)


def test_number_and_date_equivalence():
    assert normalized_text("On May 1, 2025, 1,000.00 seats") == normalized_text(
        "on 2025-05-01, 1000 seats"
    )
    docs = [
        {"id": "a", "sections": [{"ref": "p", "text": "Date: May 1, 2025"}]},
        {"id": "b", "sections": [{"ref": "p", "text": "Date: 2025-05-01"}]},
    ]
    left, right = [extract_claims(d)[0] for d in docs]
    assert validate(
        {"left": left, "right": right, "label": "CONTRADICTION", "reason": "Dates differ"}, docs
    ) == ["Equivalent quotations cannot establish a contradiction"]


def test_inconsistent_numeric_claims_cannot_be_marked_consistent():
    docs = [
        {"id": "a", "sections": [{"ref": "p", "text": "Capacity: 10 seats"}]},
        {"id": "b", "sections": [{"ref": "p", "text": "Capacity: 12 seats"}]},
    ]
    left, right = [extract_claims(d)[0] for d in docs]
    errors = validate({"left": left, "right": right, "label": "CONSISTENT", "reason": "Same"}, docs)
    assert errors == ["Otherwise identical quotations contain different numbers or dates"]
