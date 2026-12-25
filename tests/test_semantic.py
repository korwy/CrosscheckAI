"""Cross-domain candidate retrieval regression cases (topic, quote, topic, quote, relevant)."""

CASES = [
    (
        "minimum password length",
        "Passwords must contain 12 characters.",
        "password minimum length",
        "Passwords require 14 characters.",
        True,
    ),
    (
        "password minimum length",
        "Use 12 characters.",
        "password maximum length",
        "Use 64 characters.",
        False,
    ),
    (
        "retention period",
        "Records are kept 30 days.",
        "record storage duration",
        "Records are retained 60 days.",
        True,
    ),
    (
        "data retention period",
        "Data is retained 30 days.",
        "data deletion deadline",
        "Delete data within 30 days.",
        False,
    ),
    (
        "minimum age limit",
        "Applicants must be 18.",
        "minimum applicant age",
        "Applicants must be 21.",
        True,
    ),
    (
        "maximum age limit",
        "Applicants must be under 65.",
        "minimum age limit",
        "Applicants must be 18.",
        False,
    ),
    (
        "annual leave entitlement",
        "Employees receive 20 days.",
        "yearly vacation allowance",
        "Employees receive 25 days.",
        True,
    ),
    ("backup frequency", "Backups run daily.", "backup interval", "Backups run weekly.", True),
    (
        "backup frequency",
        "Backups run daily.",
        "backup retention period",
        "Backups are kept a week.",
        False,
    ),
    (
        "request timeout",
        "Requests time out after 30 seconds.",
        "request time limit",
        "Requests time out after 1 minute.",
        True,
    ),
    (
        "request timeout",
        "Requests time out after 30 seconds.",
        "connection timeout",
        "Connections expire after 1 minute.",
        False,
    ),
    (
        "maximum file size",
        "Files may be 10 MB.",
        "maximum upload size",
        "Uploads may be 20 MB.",
        True,
    ),
    ("maximum file size", "Files may be 10 MB.", "minimum file size", "Files must be 1 MB.", False),
    (
        "database encryption",
        "The database is encrypted.",
        "database encryption status",
        "The database is not encrypted.",
        True,
    ),
    (
        "database encryption",
        "The database is encrypted.",
        "network encryption",
        "The network is encrypted.",
        False,
    ),
    ("document title", "Title: Alpha", "document publication date", "Published in 2024.", False),
    ("publication identifier", "Identifier: A", "publication title", "Title: A", False),
    ("publication title", "Title: Alpha", "document title", "Title: Beta", True),
    (
        "durée de conservation des dossiers",
        "Les dossiers sont gardés 30 jours.",
        "record retention period",
        "Records are kept 60 days.",
        True,
    ),
    (
        "longitud mínima de contraseña",
        "Mínimo 12 caracteres.",
        "minimum password length",
        "At least 14 characters.",
        True,
    ),
    (
        "passwort maximale länge",
        "Höchstens 64 Zeichen.",
        "maximum password length",
        "At most 80 characters.",
        True,
    ),
    (
        "plazo máximo de respuesta",
        "Máximo 30 segundos.",
        "maximum response time",
        "At most 60 seconds.",
        True,
    ),
    (
        "minimum password length",
        "At least 12 characters.",
        "minimum username length",
        "At least 12 characters.",
        False,
    ),
    (
        "service availability",
        "Service is available.",
        "service availability date",
        "Available in June.",
        False,
    ),
    ("minimum temperature", "At least 5 °C.", "maximum temperature", "At most 30 °C.", False),
    ("maximum temperature", "At most 30 °C.", "maximum temperature limit", "At most 86 °F.", True),
    (
        "invoice payment deadline",
        "Pay within 30 days.",
        "invoice payment due date",
        "Pay within 45 days.",
        True,
    ),
    (
        "invoice payment deadline",
        "Pay within 30 days.",
        "invoice issue date",
        "Issued on Monday.",
        False,
    ),
    (
        "network access permission",
        "Access is permitted.",
        "network access prohibition",
        "Access is prohibited.",
        True,
    ),
    (
        "network access permission",
        "Access is permitted.",
        "network access logging",
        "Access is logged.",
        False,
    ),
]


def evaluate() -> dict[str, int]:
    from claimscope.matching import match

    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for a, qa, b, qb, relevant in CASES:
        left = {"doc": "a", "ref": "1", "topic": a, "quote": qa}
        right = {"doc": "b", "ref": "1", "topic": b, "quote": qb}
        found = bool(match([left, right]))
        counts[("tp" if found else "fn") if relevant else ("fp" if found else "tn")] += 1
    return counts


def test_cross_domain_candidates():
    from claimscope.matching import match

    for a, qa, b, qb, relevant in CASES:
        left = {"doc": "a", "ref": "1", "topic": a, "quote": qa}
        right = {"doc": "b", "ref": "1", "topic": b, "quote": qb}
        assert bool(match([left, right])) == relevant, (a, b)


def test_embedding_candidates_respect_property_veto(monkeypatch):
    from claimscope import embeddings
    from claimscope.matching import match

    monkeypatch.setattr(
        embeddings, "neighbors", lambda topics: {(a, b) for a in topics for b in topics if a != b}
    )
    left = {"doc": "a", "ref": "p", "topic": "employee overtime compensation", "quote": "A"}
    right = {"doc": "b", "ref": "p", "topic": "overtime pay", "quote": "B"}
    assert match([left, right]) == [(left, right)]
    left["topic"], right["topic"] = "minimum temperature", "maximum temperature"
    assert match([left, right]) == []


def test_local_embedding_retrieves_unmapped_paraphrase():
    import pytest

    from claimscope.embeddings import encoder, neighbors

    if encoder() is None:
        pytest.skip("Pinned local MiniLM snapshot is unavailable or disabled")
    a, b = "employee overtime compensation", "overtime pay"
    assert (a, b) in neighbors([a, b])


def test_generic_headings_use_source_entities():
    from claimscope.matching import match

    claims = [
        {"doc": doc, "ref": str(i), "topic": "Fee", "quote": quote}
        for i, (doc, quote) in enumerate(
            [
                ("a", "The annual membership fee is 20 dollars."),
                ("a", "The annual parking fee is 30 dollars."),
                ("b", "The membership fee is 30 dollars each year."),
                ("b", "The parking fee is 40 dollars each year."),
            ]
        )
    ]
    assert {(a["ref"], b["ref"]) for a, b in match(claims)} == {("0", "2"), ("1", "3")}


def test_context_distinguishes_generic_properties():
    from claimscope.matching import match

    claims = [
        {"doc": doc, "ref": "p", "topic": "Retention period", "quote": quote}
        for doc, quote in (
            ("a", "Invoices are retained for 30 days."),
            ("b", "Medical records are retained for 60 days."),
        )
    ]
    assert match(claims) == []


def test_context_recovers_unmapped_topic_paraphrase():
    import pytest

    from claimscope.embeddings import encoder
    from claimscope.matching import match

    if encoder() is None:
        pytest.skip("Pinned local MiniLM snapshot is unavailable or disabled")
    claims = [
        {"doc": doc, "ref": "p", "topic": topic, "quote": quote}
        for doc, topic, quote in (
            ("a", "Workforce size", "The company employs 200 people in Berlin."),
            ("b", "Staff headcount", "The company employs 250 people in Berlin."),
        )
    ]
    assert match(claims) == [(claims[0], claims[1])]


def test_turkish_property_terms_preserve_bounds():
    from claimscope.matching import match

    left = {
        "doc": "a",
        "ref": "p",
        "topic": "minimum şifre uzunluğu",
        "quote": "Şifre en az 12 karakter olmalıdır.",
    }
    right = {
        "doc": "b",
        "ref": "p",
        "topic": "minimum password length",
        "quote": "Passwords must contain at least 14 characters.",
    }
    assert match([left, right]) == [(left, right)]
    right["topic"] = "maximum password length"
    assert match([left, right]) == []
