import json
from pathlib import Path

from claimscope.matching import classify_pair, match
from claimscope.verification import validate

HOLDOUT = json.loads(
    (Path(__file__).parents[1] / "datasets/accuracy-holdout/pairs.json").read_text()
)


def claims(row):
    return [
        {"doc": doc, "ref": "p", "quote": row[side], "topic": row["topic"]}
        for doc, side in (("a", "left"), ("b", "right"))
    ]


def test_holdout_exact_topic_pairing_and_duplicate_suppression():
    for row in HOLDOUT:
        left, right = claims(row)
        assert match([left, right, left, right]) == [(left, right)]


def test_holdout_provenance_rejects_fabrication():
    for row in HOLDOUT:
        left, right = claims(row)
        docs = [{"id": c["doc"], "sections": [{"ref": "p", "text": c["quote"]}]}
                for c in (left, right)]
        finding = {"left": left, "right": dict(right, quote="Invented quotation"),
                   "label": row["label"], "reason": "Source comparison"}
        assert "right: quote is not present at reference" in validate(finding, docs)


def test_unknown_wording_does_not_establish_contradiction():
    left, right = claims({"topic": "coverage", "left": "Coverage is broad.",
                          "right": "Coverage boundaries have not been published."})
    assert classify_pair(left, right) == "INSUFFICIENT_EVIDENCE"


def test_partial_word_is_not_a_quote():
    from claimscope.verification import quote_in_text

    assert not quote_in_text("80", "Capacity is 180 seats.")
    assert quote_in_text("80 seats", "Capacity is 80 seats.")
    assert not quote_in_text("seat", "Capacity is 80 seats.")


def test_turkish_dotted_i_topic_matching():
    left, right = claims({"topic": "İzin ücreti", "left": "A", "right": "B"})
    right["topic"] = "izin ücreti"
    assert match([left, right]) == [(left, right)]


def test_numeric_conflict_requires_matching_context():
    left, right = claims({"topic": "capacity", "left": "Room holds 80 seats.",
                          "right": "Parking has 95 spaces."})
    assert classify_pair(left, right) == "AMBIGUOUS"
    right["quote"] = "Room holds 95 seats."
    assert classify_pair(left, right) == "CONTRADICTION"


def test_explicit_negation_requires_same_assertion():
    left, right = claims({"topic": "access", "left": "Visitors can enter.",
                          "right": "Visitors cannot enter."})
    assert classify_pair(left, right) == "CONTRADICTION"
    right["quote"] = "Staff cannot enter."
    assert classify_pair(left, right) == "AMBIGUOUS"


def test_scope_and_version_require_explicit_evidence():
    left, right = claims({"topic": "fee", "left": "Printing costs 2 euros for staff.",
                          "right": "Printing costs 3 euros for students."})
    assert classify_pair(left, right) == "SCOPE_DIFFERENCE"
    left["quote"] = "Version 1 opens at 09:00."
    right["quote"] = "Version 2 opens at 10:00."
    assert classify_pair(left, right) == "VERSION_DIFFERENCE"
    right["quote"] = "The opening time is not specified."
    assert classify_pair(left, right) == "INSUFFICIENT_EVIDENCE"


def holdout_scores():
    rows = list({row["topic"]: row for row in HOLDOUT}.values())
    correct = tp = fp = fn = 0
    for row in rows:
        left, right = claims(row)
        label = classify_pair(left, right)
        correct += label == row["label"]
        predicted = label == "CONTRADICTION"
        expected = row["label"] == "CONTRADICTION"
        tp += predicted and expected
        fp += predicted and not expected
        fn += not predicted and expected
    return {"support": len(rows), "correct": correct, "contradiction_tp": tp,
            "contradiction_fp": fp, "contradiction_fn": fn}


def test_holdout_contradiction_precision():
    scores = holdout_scores()
    assert scores["contradiction_fp"] == 0
    assert scores["correct"] >= 12


if __name__ == "__main__":
    print(json.dumps(holdout_scores(), indent=2))
