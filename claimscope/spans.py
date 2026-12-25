"""Address original text with deterministic, section-local ranges of sentence spans."""

from __future__ import annotations

import re

from claimscope.verification import quote_in_text


def prepare(document: dict) -> tuple[dict, dict]:
    """Produce model-visible spans and a private index of original offsets."""
    sections: list[dict] = []
    index: dict[str, dict] = {}
    for section in document["sections"]:
        text = section["text"]
        spans: list[dict] = []
        # Offsets preserve the original text between selected spans.
        for line in re.finditer(r"[^\n]+", text):
            start = line.start()
            for boundary in re.finditer(r"(?<=[.!?])\s+(?=[A-Z0-9])", line.group()):
                _add_span(
                    text, start, line.start() + boundary.start(), spans, index, section["ref"]
                )
                start = line.start() + boundary.end()
            _add_span(text, start, line.end(), spans, index, section["ref"])
        sections.append({"ref": section["ref"], "spans": spans})
    return {"id": document["id"], "sections": sections}, index


def _add_span(text, start, end, spans, index, ref):
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        return
    id = f"s{len(index) + 1}"
    spans.append({"id": id, "text": text[start:end]})
    index[id] = {"ref": ref, "start": start, "end": end}


def resolve(selection: dict, document: dict, index: dict) -> dict:
    """Resolve only ordered spans in the specified section and optional exact narrowing."""
    try:
        ref, start, end, topic, narrow = (
            selection[k] for k in ("ref", "start", "end", "topic", "quote")
        )
        if not all(isinstance(v, str) for v in (ref, start, end, topic, narrow)):
            raise ValueError("Span fields must be strings")
        if not topic.strip():
            raise ValueError("A topic is required")
        a, b = index[start], index[end]
        if a["ref"] != ref or b["ref"] != ref or a["start"] > b["start"]:
            raise ValueError("Spans must be ordered within the selected section")
        text = next(s["text"] for s in document["sections"] if s["ref"] == ref)
        quote = text[a["start"] : b["end"]]
        if narrow:
            if not narrow.strip() or narrow not in quote or not quote_in_text(narrow, quote):
                raise ValueError("Narrow quote must occur exactly in the selected span range")
            quote = narrow
        return {"doc": document["id"], "ref": ref, "quote": quote, "topic": topic}
    except (KeyError, StopIteration, TypeError) as exc:
        raise ValueError("Unknown document section or span") from exc


def prepare_many(documents: list[dict]) -> tuple[list[dict], dict]:
    prepared = []
    indexes = {}
    for document in documents:
        visible, index = prepare(document)
        prepared.append(visible)
        indexes[document["id"]] = (document, index)
    return prepared, indexes


def resolve_many(selection: dict, indexes: dict) -> dict:
    try:
        document, index = indexes[selection["doc"]]
    except (KeyError, TypeError) as exc:
        raise ValueError("Unknown document") from exc
    return resolve(selection, document, index)
