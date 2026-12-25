"""Extract addressable text sections from supported documents."""

import re
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


def _sections(path: Path) -> list[dict[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with pymupdf.open(path) as pdf:
            return [
                {"ref": f"page:{i + 1}", "text": page.get_text().strip()}
                for i, page in enumerate(pdf)
                if page.get_text().strip()
            ]
    if suffix == ".docx":
        doc = Document(str(path))
        sections = []
        paragraph_number = 0
        table_number = 0
        for block in doc.iter_inner_content():
            if isinstance(block, Paragraph):
                paragraph_number += 1
                if block.text.strip():
                    sections.append(
                        {"ref": f"paragraph:{paragraph_number}", "text": block.text.strip()}
                    )
            elif isinstance(block, Table):
                table_number += 1
                for i, row in enumerate(block.rows, 1):
                    content = " | ".join(cell.text.strip() for cell in row.cells)
                    if content.strip(" |"):
                        sections.append({"ref": f"table:{table_number}:row:{i}", "text": content})
        return sections
    if suffix == ".txt":
        text = path.read_text(encoding="utf-8-sig")
        paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
        return [
            {"ref": f"paragraph:{i}", "text": paragraph.strip()}
            for i, paragraph in enumerate(paragraphs, 1)
            if paragraph.strip()
        ]
    raise ValueError(f"Unsupported file type: {path.name}")


def load_documents(paths: list[str]) -> list[dict[str, Any]]:
    """Read PDF pages and DOCX/TXT paragraphs using filenames as document IDs."""
    files = [Path(path) for path in paths]
    names = [path.name.casefold() for path in files]
    if len(names) != len(set(names)):
        raise ValueError("Document filenames must be unique")
    documents = []
    for path in files:
        sections = _sections(path)
        if not sections:
            raise ValueError(f"No extractable text in {path.name}")
        documents.append({"id": path.name, "sections": sections})
    return documents
