"""Validate evidence provenance and normalize common dates and quantities."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

LABELS = frozenset(
    {
        "CONTRADICTION",
        "CONSISTENT",
        "SCOPE_DIFFERENCE",
        "VERSION_DIFFERENCE",
        "AMBIGUOUS",
        "INSUFFICIENT_EVIDENCE",
    }
)

_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ),
        1,
    )
    for name in names
}
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))


def normalized_text(text: str) -> str:
    """Normalize whitespace, case, ISO and English dates, and numeric formatting."""
    text = " ".join(text.casefold().split())

    def month_date(match: re.Match[str]) -> str:
        if match.group(1).isdigit():
            day, month, year = int(match.group(1)), _MONTHS[match.group(2)], int(match.group(3))
        else:
            month, day, year = _MONTHS[match.group(1)], int(match.group(2)), int(match.group(3))
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return match.group()

    text = re.sub(rf"\b(\d{{1,2}})\s+({_MONTH_PATTERN})\s+(\d{{4}})\b", month_date, text)
    text = re.sub(rf"\b({_MONTH_PATTERN})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", month_date, text)

    def number(match: re.Match[str]) -> str:
        try:
            value = Decimal(match.group().replace(",", ""))
            return format(value.normalize(), "f")
        except InvalidOperation:
            return match.group()

    # Preserve valid clock minutes, ISO dates and dotted version identifiers.
    parts = re.split(
        r"(\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\b\d{4}-\d{2}-\d{2}\b|\b\d+(?:\.\d+){2,}\b)", text
    )
    return "".join(
        part
        if i % 2
        else re.sub(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", number, part)
        for i, part in enumerate(parts)
    )


def normalize_assertion(text: str) -> str:
    """Canonicalize a limited set of equivalent facts without discarding scope or units."""

    def clock(m: re.Match[str]) -> str:
        hour = int(m[1]) % 12 + (12 if m[3] == "pm" else 0)
        return f"{hour:02}:{m[2] or '00'}"

    value = normalized_text(text)
    value = re.sub(r"\b(1[0-2]|[1-9])(?::([0-5]\d))?\s*(am|pm)\b", clock, value)
    value = re.sub(r"(?<![\w$])\$(\d+(?:\.\d+)?)\b", r"\1 dollars", value)
    value = re.sub(r"\bhas room for (?=\d+ (?:people|persons|guests|attendees)\b)", "holds ", value)
    value = re.sub(
        r"\binspections of ([a-z ]{1,80}?) (?:happen|occur) every ",
        r"\1 is inspected every ",
        value,
    )
    return value


def _quantity_pattern(text: str) -> tuple[str, tuple[str, ...]]:
    """Return a text skeleton and its normalized numeric/date values."""
    values = []

    def replace(match: re.Match[str]) -> str:
        values.append(match.group())
        return "<value>"

    skeleton = re.sub(
        r"\b\d{4}-\d{2}-\d{2}\b|(?<![\w.])\d+(?:\.\d+)?",
        replace,
        normalized_text(text),
    )
    return skeleton, tuple(values)


def quote_in_text(quote: str, text: str) -> bool:
    """Check a whitespace-normalized quotation without accepting partial words."""
    quote, text = " ".join(quote.split()), " ".join(text.split())
    if not quote:
        return False
    left = r"(?<!\w)" if re.match(r"\w", quote[0]) else ""
    right = r"(?!\w)" if re.match(r"\w", quote[-1]) else ""
    return re.search(left + re.escape(quote) + right, text) is not None


def validate(finding: dict[str, Any], documents: list[dict[str, Any]]) -> list[str]:
    """Return structural/provenance errors for a proposed finding."""
    errors = []
    label = finding.get("label")
    if label not in LABELS:
        errors.append("Unknown label")
    if not isinstance(finding.get("reason"), str) or not finding["reason"].strip():
        errors.append("A reason is required")
    index = {doc["id"]: {s["ref"]: s["text"] for s in doc["sections"]} for doc in documents}
    claims = []
    for side in ("left", "right"):
        claim = finding.get(side)
        if not isinstance(claim, dict):
            errors.append(f"{side}: missing claim")
            continue
        claims.append(claim)
        doc, ref, quote = (claim.get(key) for key in ("doc", "ref", "quote"))
        if not (
            isinstance(doc, str)
            and doc.strip()
            and isinstance(ref, str)
            and ref.strip()
            and isinstance(quote, str)
            and quote.strip()
        ):
            errors.append(f"{side}: doc, ref and quote are required")
        elif doc not in index:
            errors.append(f"{side}: unknown document {doc}")
        elif ref not in index[doc]:
            errors.append(f"{side}: unknown reference {ref}")
        elif not quote_in_text(quote, index[doc][ref]):
            errors.append(f"{side}: quote is not present at reference")
        if not isinstance(claim.get("topic"), str) or not claim["topic"].strip():
            errors.append(f"{side}: topic is required")
    if len(claims) == 2:
        left, right = claims
        if left.get("doc") == right.get("doc"):
            errors.append("Claims must come from different documents")
        if (
            label == "CONTRADICTION"
            and all(isinstance(c.get("quote"), str) for c in claims)
            and normalized_text(left["quote"]) == normalized_text(right["quote"])
        ):
            errors.append("Equivalent quotations cannot establish a contradiction")
        if label == "CONSISTENT" and all(isinstance(c.get("quote"), str) for c in claims):
            a, av = _quantity_pattern(left["quote"])
            b, bv = _quantity_pattern(right["quote"])
            if a == b and av != bv:
                errors.append("Otherwise identical quotations contain different numbers or dates")
    return errors


def classify_pair(left: dict[str, str], right: dict[str, str]) -> str:
    """Offline baseline classification."""
    from claimscope.matching import classify_pair as classify

    return classify(left, right)


def guard_agreement(finding: dict) -> dict:
    """Route uncertain qualitative comparisons to a reviewer, keeping the original reason."""
    if finding.get("label") != "CONSISTENT":
        return finding
    a, b = (finding[side]["quote"] for side in ("left", "right"))
    if normalized_text(a) == normalized_text(b):
        return finding
    uncertainty = r"\b(?:unclear|uncertain|ambiguous|undetermined|inconclusive)\b"
    possibility = r"\b(?:may|might|possibly|perhaps|could)\b"
    if any(
        re.search(uncertainty, x, re.IGNORECASE) and re.search(possibility, y, re.IGNORECASE)
        for x, y in ((a, b), (b, a))
    ):
        return dict(
            finding,
            label="AMBIGUOUS",
            proposed_label="CONSISTENT",
            original_reason=finding["reason"],
            reason="One source explicitly expresses uncertainty and the other describes "
            "a possibility. Review the scope and wording before confirming agreement.",
        )
    return finding
