import collections
import json

from benchmarks.multi100_scenario.generate import generate


def test_hundred_facts_each_in_two_documents(tmp_path):
    generate(tmp_path)
    truth = json.loads((tmp_path / "truth.json").read_text())
    docs = {p.name: p.read_text() for p in tmp_path.glob("*.txt")}
    assert len(truth) == 100 and len({t["topic"] for t in truth}) == 100
    assert collections.Counter(t["label"] for t in truth)["CONTRADICTION"] == 40
    for fact in truth:
        for name, text in docs.items():
            expected = 1 if name in (fact["left"], fact["right"]) else 0
            assert text.count(fact["topic"] + ":") == expected
