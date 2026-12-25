"""Bound extraction inputs while retaining original document and section addresses."""

MAX_CHARS = 12000


def extraction_chunks(document, limit=MAX_CHARS):
    """Keep short documents together and split long sections at whitespace."""
    if limit < 1:
        raise ValueError("Chunk limit must be positive")
    chunks = []
    sections: list[dict] = []
    size = 0

    def flush():
        nonlocal sections, size
        if sections:
            chunks.append({"id": document["id"], "sections": sections})
            sections, size = [], 0

    for section in document["sections"]:
        text = section["text"]
        if len(text) > limit:
            flush()
        while len(text) > limit:
            cut = text.rfind(" ", 0, limit + 1)
            if cut < limit // 2:
                cut = limit
            chunks.append(
                {
                    "id": document["id"],
                    "sections": [{"ref": section["ref"], "text": text[:cut]}],
                }
            )
            text = text[cut:]
        if size + len(text) > limit:
            flush()
        if text:
            sections.append({"ref": section["ref"], "text": text})
            size += len(text)
    flush()
    return chunks
