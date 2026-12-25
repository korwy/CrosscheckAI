"""Offline checks against public NIST source excerpts."""

import json
from pathlib import Path

import pytest

from claimscope.ingestion import load_documents
from claimscope.runtime import run
from claimscope.verification import quote_in_text, validate

ROOT = Path(__file__).resolve().parents[1] / "datasets" / "nist"
OLD = "NIST-800-63B-2017-excerpt.pdf"
NEW = "NIST-800-63B-4-2025-excerpt.pdf"


@pytest.fixture
def documents():
    return load_documents([str(ROOT / OLD), str(ROOT / NEW)])


def test_page_identity_and_map(documents):
    assert [d["id"] for d in documents] == [OLD, NEW]
    assert [[s["ref"] for s in d["sections"]] for d in documents] == [
        ["page:1", "page:2"],
        ["page:1"],
    ]
    mapping = json.loads((ROOT / "page-map.json").read_text())
    assert [e["original_page"] for e in mapping[OLD]] == [24, 25]
    assert [e["original_page"] for e in mapping[NEW]] == [25]


def test_independent_password_scopes(documents):
    old, new = documents
    a, b = (s["text"] for s in old["sections"])
    c = new["sections"][0]["text"]
    assert quote_in_text(
        "Memorized secrets SHALL be at least 8 characters in length if chosen by the subscriber.", a
    )
    assert quote_in_text(
        "Memorized secrets chosen randomly by the CSP or verifier SHALL be at least 6 characters", a
    )
    assert quote_in_text(
        "Verifiers and CSPs SHALL require passwords that are used as a single-factor authentication mechanism to be a minimum of 15 characters in length.",
        c,
    )
    assert quote_in_text(
        "authentication processes to be shorter but SHALL require them to be a minimum of eight characters in length.",
        c,
    )
    assert not quote_in_text(
        "Memorized secrets SHALL be at least 8 characters in length if chosen by the subscriber.", b
    )


def test_composition_and_compromise_exceptions(documents):
    old = documents[0]["sections"][1]["text"]
    new = documents[1]["sections"][0]["text"]
    for text, phrases in [
        (
            old,
            [
                "Verifiers SHOULD NOT impose other composition rules",
                "Verifiers SHOULD NOT require memorized secrets to be changed arbitrarily",
                "However, verifiers SHALL force a change if there is evidence of compromise of the authenticator.",
            ],
        ),
        (
            new,
            [
                "Verifiers and CSPs SHALL NOT impose other composition rules",
                "Verifiers and CSPs SHALL NOT require subscribers to change passwords periodically.",
                "However, verifiers SHALL force a change if there is evidence that the authenticator has been compromised.",
            ],
        ),
    ]:
        assert all(quote_in_text(phrase, text) for phrase in phrases)


def test_wrong_page_and_changed_number_are_invalid(documents):
    left = {
        "doc": OLD,
        "ref": "page:1",
        "topic": "password minimum",
        "quote": "Memorized secrets SHALL be at least 8 characters in length if chosen by the subscriber.",
    }
    right = {
        "doc": NEW,
        "ref": "page:1",
        "topic": "password minimum",
        "quote": "Verifiers and CSPs SHALL require passwords that are used as a single-factor authentication mechanism to be a minimum of 15 characters in length.",
    }
    finding = {
        "left": left,
        "right": right,
        "label": "VERSION_DIFFERENCE",
        "reason": "Different editions and scopes.",
    }
    assert validate(finding, documents) == []
    assert "left: quote is not present at reference" in validate(
        dict(finding, left=dict(left, ref="page:2")), documents
    )
    assert "right: quote is not present at reference" in validate(
        dict(finding, right=dict(right, quote=right["quote"].replace("15", "12"))), documents
    )
    assert "left: unknown document missing.pdf" in validate(
        dict(finding, left=dict(left, doc="missing.pdf")), documents
    )


def test_flattened_table_preserves_warning():
    text = (ROOT / "new-page-22.txt").read_text()
    assert "non-normative summary" in text
    assert "Requirement\nAAL1\nAAL2\nAAL3" in text
    assert "* Password\n" in text
    assert "Permitted \nAuthenticator \nTypes" in text


def test_offline_excerpt_workflow(tmp_path):
    result = run(
        [str(ROOT / OLD), str(ROOT / NEW)],
        str(tmp_path / "run"),
        provider="mock",
        max_tasks=10000,
        max_calls=10000,
    )
    assert result["state"] in ("review", "complete")
    assert all(task["status"] == "done" for task in result["tasks"])
