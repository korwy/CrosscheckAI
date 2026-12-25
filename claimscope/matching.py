"""Deterministic candidate generation for claims sharing a topic."""

import re
import unicodedata
from functools import cache
from itertools import combinations
from typing import Any


def _topic(value: str) -> str:
    # Turkish capital dotted I case-folds to i plus a combining dot.
    folded = unicodedata.normalize("NFC", value.casefold()).replace("i\u0307", "i")
    return " ".join(re.findall(r"\w+", folded))


def _property(topic: str) -> str | None:
    """Recognize equivalent property names while leaving scope in the evidence."""
    words = set(topic.split())
    credential = bool(words & {"password", "passwords"}) or (
        bool(words & {"memorized", "memorised"}) and bool(words & {"secret", "secrets"})
    )
    if credential and words & {"minimum", "min"} and words & {"length", "lengths"}:
        return "credential minimum length"
    if credential and words & {"maximum", "max"} and words & {"length", "lengths"}:
        return "credential maximum length"
    if credential and words & {"composition", "complexity"} and words & {"rules", "requirements"}:
        return "credential composition requirements"
    change = bool(words & {"change", "changes", "changing"})
    if change and (credential or "authenticator" in words):
        if words & {"compromise", "compromised"}:
            return "credential compromise change"
        if words & {"periodic", "periodically", "arbitrary", "arbitrarily"}:
            return "credential periodic change"
    return None


def _metadata_property(topic: str) -> str | None:
    words = set(topic.split())
    if not words & {"publication", "document", "identifier", "title", "date", "availability"}:
        return None
    for property_name in ("identifier", "title", "date", "availability", "version", "subject"):
        if property_name in words:
            return property_name
    return None


def _candidate_indices(claims, prepare, dense):
    """Lexical matches require a shared token, exact topic or known property.

    Keep the exhaustive path for semantic matches which can share no tokens.
    Emit pairs in the original order so checkpoint IDs stay deterministic.
    """
    if dense or len(claims) < 64:
        yield from combinations(range(len(claims)), 2)
        return
    postings: dict[tuple[str, str], list[int]] = {}
    keys = []
    for index, claim in enumerate(claims):
        topic, prop, words = prepare(claim["topic"])
        row = [("word", w) for w in words] + [("topic", topic)]
        if prop:
            row.append(("property", prop))
        keys.append(row)
        for key in row:
            postings.setdefault(key, []).append(index)
    for i, row in enumerate(keys):
        for j in sorted({j for key in row for j in postings[key] if j > i}):
            yield i, j


# Process words can make two unrelated subjects sound like the same topic.
_PROCESS = frozenset(
    [
        "change",
        "check",
        "condition",
        "contact",
        "discussion",
        "explanation",
        "feedback",
        "location",
        "pre",
        "problem",
        "question",
        "recording",
        "reporting",
        "return",
        "review",
        "schedule",
        "sharing",
        "status",
        "timing",
        "update",
        "announcement",
        "use",
        "source",
        "upkeep",
    ]
)


def different_subjects(left: dict, right: dict) -> bool:
    """Reject a process-only overlap when both quotes confirm distinct qualifiers."""
    from .semantics import tokens

    if left["topic"] == right["topic"]:
        return False
    a, b = tokens(left["topic"]), tokens(right["topic"])

    # When both texts explicitly name a subject and a measurable property,
    # reject cross-venue and cross-property matches supported only by the heading.
    def heading(claim):
        title, sep, body = claim["quote"].partition(":")
        if not sep or _topic(title) != _topic(claim["topic"]):
            return None
        prop = re.search(
            r" (?:opening time|closing time|booking fee|inspection interval|"
            r"capacity|opening hours|price|height|weight|area|length|width)$",
            _topic(title),
        )
        if not prop:
            return None
        subject = _topic(title)[: prop.start()]
        if not subject or f" {subject} " not in " " + _topic(body) + " ":
            return None
        return tokens(subject), prop.group().strip()

    first, second = heading(left), heading(right)
    if first and second and all((first[0], second[0])):
        if first[1] != second[1]:
            return True
        if first[0] - second[0] and second[0] - first[0]:
            return True
    common = a & b
    if not common & _PROCESS or len(common) < 2:
        return False
    if len(common - _PROCESS) > 1:
        return False
    only_a, only_b = (a - b) - _PROCESS, (b - a) - _PROCESS
    qa, qb = tokens(left["quote"]), tokens(right["quote"])
    # Keep potential conflicts in quantities, dates, requirements or negation.
    if re.search(
        r"\d|\b(?:not|must|shall|never|cannot|may|unless)\b",
        left["quote"] + " " + right["quote"],
        re.IGNORECASE,
    ):
        return False
    if only_a & (qa - qb) and only_b & (qb - qa):
        return True

    # A process word can also be the head noun of an object. Compare only
    # explicit multiword names attested in one source and absent from the other.
    def subject(claim, other):
        words = _topic(claim["topic"]).split()
        own = " " + _topic(claim["quote"]) + " "
        other_text = " " + _topic(other["quote"]) + " "
        for count in range(min(len(words), 6), 1, -1):
            phrase = " " + " ".join(words[:count]) + " "
            if phrase in own and phrase not in other_text:
                return words[:count]
        return []

    x, y = subject(left, right), subject(right, left)
    return bool(
        x and y and x[-1] != y[-1] and set(x) & set(y) and (set(x) - set(y)) and (set(y) - set(x))
    )


def match(claims: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Return deduplicated cross-document candidates with compatible properties."""
    from .semantics import similar, tokens

    @cache
    def prepare(topic: str) -> tuple[str, str | None, frozenset[str]]:
        normalized = _topic(topic)
        canonical = tokens(topic)
        return (
            normalized,
            _property(normalized) or _property(" ".join(sorted(canonical))),
            canonical,
        )

    from .embeddings import context_neighbors, neighbors

    topics = sorted({c["topic"] for c in claims if c["topic"]})
    semantic_neighbors = neighbors(topics) if len({c["doc"] for c in claims}) > 1 else set()
    unique_claims = list({id(c): c for c in claims}.values())
    contextual_neighbors = (
        context_neighbors(unique_claims) if len({c["doc"] for c in claims}) > 1 else set()
    )
    pairs = []
    seen = set()
    for i, j in _candidate_indices(claims, prepare, semantic_neighbors or contextual_neighbors):
        left, right = claims[i], claims[j]
        if left["doc"] == right["doc"]:
            continue
        a, property_a, tokens_a = prepare(left["topic"])
        b, property_b, tokens_b = prepare(right["topic"])
        if not a or not b:
            continue
        if a != b:
            if property_a or property_b:
                if property_a != property_b:
                    continue
            elif not similar(tokens_a, tokens_b):
                # Embeddings may recover unfamiliar paraphrases, but explicit
                # bounds, metadata fields and distinct properties remain separate.
                from .semantics import BOUNDS, PROPERTIES, similar

                meta_a, meta_b = _metadata_property(a), _metadata_property(b)
                pa, pb = tokens_a & PROPERTIES, tokens_b & PROPERTIES
                if (
                    (
                        (left["topic"], right["topic"]) not in semantic_neighbors
                        and (id(left), id(right)) not in contextual_neighbors
                    )
                    or (tokens_a & BOUNDS) != (tokens_b & BOUNDS)
                    or (meta_a != meta_b and (meta_a or meta_b))
                    or (pa and pb and not pa & pb)
                ):
                    continue
        key = tuple(sorted((c["doc"], c["ref"], c["quote"]) for c in (left, right)))
        if key not in seen:
            seen.add(key)
            pairs.append((left, right))
    return [(a, b) for a, b in _contextualize(pairs, prepare) if not different_subjects(a, b)]


_GENERIC = {
    "capacity",
    "rate",
    "fee",
    "access",
    "limit",
    "duration",
    "cost",
    "amount",
    "time",
    "period",
    "policy",
    "requirement",
    "security",
    "status",
    "price",
    "payment",
    "level",
    "threshold",
    "value",
    "number",
    "count",
}
_CONTEXT_STOP = {
    "the",
    "a",
    "an",
    "of",
    "for",
    "to",
    "in",
    "and",
    "or",
    "is",
    "are",
    "be",
    "must",
    "shall",
    "may",
    "can",
    "not",
    "have",
    "has",
    "with",
    "by",
    "than",
    "at",
    "least",
    "most",
    "after",
    "within",
    "from",
    "as",
    "it",
    "this",
    "that",
    "holds",
    "hold",
    "kept",
    "keep",
    "retained",
    "retain",
    "stored",
    "store",
    "required",
    "require",
    "days",
    "day",
    "hours",
    "hour",
    "minutes",
    "minute",
    "seconds",
    "second",
    "percent",
    "per",
    "maximum",
    "minimum",
    "annual",
    "annually",
    "year",
    "years",
    "monthly",
    "month",
    "months",
    "dollar",
    "dollars",
    "euro",
    "euros",
    "each",
    "old",
    "age",
    "capacity",
    "fee",
    "fees",
    "cost",
    "amount",
    "period",
    "duration",
    "rate",
}


def _context_anchors(quote: str, topic: str) -> set[str]:
    from .semantics import canonical_word

    def canonical(text: str) -> set[str]:
        words = _topic(text).split()
        return {
            canonical_word(w)
            if canonical_word(w) != w
            else (w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
            for w in words
            if not w.isdigit()
        }

    return canonical(quote) - canonical(topic) - _CONTEXT_STOP


def _contextualize(pairs: list, prepare: Any) -> list:
    """Use quotation context to disambiguate generic headings and rank fuzzy matches."""
    from .embeddings import context_scores
    from .semantics import BOUNDS, PROPERTIES, similar

    if not pairs:
        return pairs
    claims = list({id(c): c for pair in pairs for c in pair}.values())
    indices = {id(c): i for i, c in enumerate(claims)}
    texts = [c["topic"] + ". " + " ".join(c["quote"].split())[:320] for c in claims]
    scores = context_scores(texts)
    # Compare only eligible cross-document edges. Rank within each target
    # document so a third document cannot displace a valid counterpart.
    best: dict[tuple[int, str], list[tuple[float, int]]] = {}
    for left, right in pairs:
        i, j = indices[id(left)], indices[id(right)]
        score = float(scores[i, j]) if scores is not None else 0.0
        best.setdefault((i, right["doc"]), []).append((score, j))
        best.setdefault((j, left["doc"]), []).append((score, i))
    for entries in best.values():
        entries.sort(reverse=True)
    out = []
    for left, right in pairs:
        i, j = indices[id(left)], indices[id(right)]
        a, pa, ta = prepare(left["topic"])
        b, pb, tb = prepare(right["topic"])
        # Established credential aliases and metadata fields have explicit
        # property identity even when their source sentences differ greatly.
        if (pa and pa == pb) or (_metadata_property(a) and a == b):
            out.append((left, right))
            continue
        if a != b and similar(ta, tb):
            out.append((left, right))
            continue
        generic = a == b and (
            len(ta) == 1 or (len(ta) <= 2 and ta <= (PROPERTIES | BOUNDS | _GENERIC))
        )
        fuzzy = a != b and not pa
        if not generic and not fuzzy:
            out.append((left, right))
            continue
        score = float(scores[i, j]) if scores is not None else 0.0
        anchors_a = _context_anchors(left["quote"], left["topic"])
        anchors_b = _context_anchors(right["quote"], right["topic"])
        shared = anchors_a & anchors_b
        turkish_a = bool(set((left["topic"] + left["quote"]).casefold()) & set("çğıöşü"))
        turkish_b = bool(set((right["topic"] + right["quote"]).casefold()) & set("çğıöşü"))
        if fuzzy and turkish_a != turkish_b and not shared and not ta & tb:
            continue
        if scores is None:
            if generic and anchors_a and anchors_b and not shared:
                continue
        elif score < (0.70 if fuzzy else 0.48) or (
            generic and anchors_a and anchors_b and not shared and score < 0.93
        ):
            continue
        # Ambiguous generic matches need a clear reciprocal preference.
        if generic or not shared:
            ambiguous = False
            for key, target in (((i, right["doc"]), j), ((j, left["doc"]), i)):
                entries = best[key]
                if len(entries) > 1:
                    top, second = entries[0], entries[1]
                    if (
                        top[0] - second[0] >= 0.045
                        and top[1] != target
                        or top[0] - second[0] < 0.045
                        and not shared
                    ):
                        ambiguous = True
            if ambiguous:
                continue
        out.append((left, right))
    return out


def extract_claims(document: dict[str, Any]) -> list[dict[str, str]]:
    """Offline baseline for documents written as 'Topic: assertion' lines."""
    claims = []
    for section in document["sections"]:
        for line in section["text"].splitlines():
            topic, separator, assertion = line.partition(":")
            if separator and topic.strip() and assertion.strip():
                claims.append(
                    {
                        "doc": document["id"],
                        "ref": section["ref"],
                        "quote": line.strip(),
                        "topic": topic.strip(),
                    }
                )
    return claims


def classify_pair(left: dict[str, str], right: dict[str, str]) -> str:
    """Conservative offline baseline for explicitly marked synthetic claims."""
    from claimscope.verification import normalize_assertion

    a, b = normalize_assertion(left["quote"]), normalize_assertion(right["quote"])
    if a == b:
        return "CONSISTENT"
    combined = a + " " + b
    if re.search(
        r"\b(?:insufficient evidence|not specified|not (?:yet )?been published|"
        r"no .{0,40} (?:provided|given|published)|"
        r"(?:gives?|provides?|contains?) no .{1,40})\b",
        combined,
    ):
        return "INSUFFICIENT_EVIDENCE"
    version_pattern = r"\b(?:version|release|sürüm)\s+(\d+(?:\.\d+)*)"
    version_a, version_b = re.search(version_pattern, a), re.search(version_pattern, b)
    if version_a and version_b and version_a[1] != version_b[1]:
        return "VERSION_DIFFERENCE"
    scope_pattern = r"\bscope\s+([\w-]+)"
    scope_a, scope_b = re.search(scope_pattern, a), re.search(scope_pattern, b)
    if scope_a and scope_b and scope_a[1] != scope_b[1]:
        return "SCOPE_DIFFERENCE"
    # Compare explicit applicability phrases only when the remaining text agrees.
    for_pattern = r"\s+for\s+([\w -]+)(?=[.!?]?$)"
    for_a, for_b = re.search(for_pattern, a), re.search(for_pattern, b)
    if for_a and for_b and for_a[1][0].isalpha() and for_b[1][0].isalpha() and for_a[1] != for_b[1]:
        from claimscope.verification import _quantity_pattern

        base_a = a[: for_a.start()].rstrip()
        base_b = b[: for_b.start()].rstrip()
        if _quantity_pattern(base_a)[0] == _quantity_pattern(base_b)[0]:
            return "SCOPE_DIFFERENCE"
    if "unclear" in combined or re.search(r"\b(?:may|might|possibly)\b", combined):
        return "AMBIGUOUS"

    # Explicit negation of an otherwise identical assertion establishes opposition.
    def without_negation(text: str) -> tuple[str, bool]:
        text, n = re.subn(r"\b(is|are|was|were|does|do|did|can|will|must) not\b", r"\1", text)
        text, m = re.subn(r"\bcannot\b", "can", text)
        return text, bool(n or m)

    positive_a, negative_a = without_negation(a)
    positive_b, negative_b = without_negation(b)
    if positive_a == positive_b and negative_a != negative_b:
        return "CONTRADICTION"
    # Only infer a numeric conflict when all nonnumeric wording is identical.
    from claimscope.verification import _quantity_pattern

    skeleton_a, va = _quantity_pattern(a)
    skeleton_b, vb = _quantity_pattern(b)
    if skeleton_a == skeleton_b and va and vb and va != vb:
        return "CONTRADICTION"
    return "AMBIGUOUS"
