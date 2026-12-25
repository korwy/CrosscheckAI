import json

from benchmarks.long_scenario.generate import generate


def test_long_scenario_is_deterministic_and_well_formed(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    generate(first)
    generate(second)
    files = ("handbook-1.txt", "handbook-2.txt", "truth.json", "positions.json")
    assert all((first / name).read_bytes() == (second / name).read_bytes() for name in files)

    truth = json.loads((first / "truth.json").read_text())
    positions = json.loads((first / "positions.json").read_text())
    assert len(truth) == 30
    assert {label: sum(row["label"] == label for row in truth) for label in
            ("CONTRADICTION", "CONSISTENT", "SCOPE_DIFFERENCE", "VERSION_DIFFERENCE", "AMBIGUOUS")} == {
                "CONTRADICTION": 12, "CONSISTENT": 8, "SCOPE_DIFFERENCE": 4,
                "VERSION_DIFFERENCE": 4, "AMBIGUOUS": 2,
            }
    docs = [(first / name).read_text() for name in files[:2]]
    assert all(115_000 <= len(doc) <= 130_000 for doc in docs)
    assert all(doc.count(f"{row['topic']}:") == 1 for row in truth for doc in docs)
    assert set(positions) == {row["topic"] for row in truth}
    assert all(2 <= section <= 59 for section in positions.values())
    assert min(positions.values()) == 2
    assert max(positions.values()) == 59
