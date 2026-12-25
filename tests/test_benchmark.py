from benchmarks.run import score


def test_score_counts_missing_wrong_and_duplicates():
    result = score(
        {"a": "CONSISTENT", "b": "CONTRADICTION", "c": "AMBIGUOUS"},
        [("a", "CONSISTENT"), ("a", "CONSISTENT"), ("b", "CONSISTENT"), ("x", "AMBIGUOUS")],
    )
    assert result["correct"] == 1
    assert result["accuracy"] == 0.3333
    assert result["micro"] == {"precision": 0.25, "recall": 0.3333, "f1": 0.2857}
