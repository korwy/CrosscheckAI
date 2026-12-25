"""Measure data sent to the two assessment roles on archived, immutable inputs.

Run from the project root with uv run --with tiktoken python -m benchmarks.replay.
This is a development-set replay, never a fresh model accuracy measurement.
"""

import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from benchmarks.run import _topic, binary_score, score
from claimscope.matching import match
from claimscope.runtime import _batch_payload, pair_id
from claimscope.verification import guard_agreement, validate


def main():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    root = Path(__file__).resolve().parents[1]
    source = root / "evidence/archive/parallel/claimscope.sqlite3"
    db = sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)
    documents = json.loads(db.execute("SELECT value FROM meta WHERE key='documents'").fetchone()[0])
    claims = json.loads(db.execute("SELECT payload FROM tasks WHERE kind='match'").fetchone()[0])[
        "claims"
    ]
    rows = db.execute(
        "SELECT kind,payload,result FROM tasks WHERE kind IN ('compare','verify')"
    ).fetchall()
    db.close()
    original, decisions = {}, {"compare": {}, "verify": {}}
    before = 0
    for role, payload, result in rows:
        data = json.loads(payload)
        before += len(enc.encode_ordinary(json.dumps(data, ensure_ascii=False)))
        original.update({p["id"]: p for p in data["pairs"]})
        decisions[role].update({f["id"]: f for f in json.loads(result)["assessments"]})

    times = []
    kept = {}
    for trial in range(3):
        start = perf_counter()
        candidates = {
            pair_id(a, b): {"id": pair_id(a, b), "left": a, "right": b} for a, b in match(claims)
        }
        times.append(round(perf_counter() - start, 4))
        if trial and candidates != kept:
            raise ValueError("Candidate selection changed between trials.")
        kept = candidates
    groups = defaultdict(list)
    for item in kept.values():
        groups[tuple(sorted([item["left"]["doc"], item["right"]["doc"]]))].append(item)
    after = calls = 0
    for group in groups.values():
        for offset in range(0, len(group), 40):
            payload = _batch_payload(group[offset : offset + 40], documents)
            after += 2 * len(
                enc.encode_ordinary(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
            )
            calls += 2
    # Labels enter only after candidate generation and packing.
    dataset = root / "datasets/multi100"

    def key(a, b, topic):
        return "|".join(sorted((a, b))) + ":" + topic.casefold().strip()

    truth = {
        key(t["left"], t["right"], t["topic"]): t["label"]
        for t in json.loads((dataset / "truth.json").read_text(encoding="utf-8"))
    }
    text = {p.name: p.read_text(encoding="utf-8") for p in dataset.glob("*.txt")}

    def measure(items, apply_guard):
        predictions = []
        adjusted = 0
        for i, pair in items.items():
            if i not in original:
                continue
            a, b = decisions["compare"][i], decisions["verify"][i]
            f = dict(
                pair,
                label=a["label"] if a["label"] == b["label"] else "AMBIGUOUS",
                reason=a["reason"],
            )
            if validate(f, documents) or validate(dict(pair, **b), documents):
                continue
            if apply_guard:
                f = guard_agreement(f)
                adjusted += "proposed_label" in f
            predictions.append(
                (key(pair["left"]["doc"], pair["right"]["doc"], _topic(pair, text)), f["label"])
            )
        stats = score(truth, predictions)
        return {
            "candidate_pairs": len(items),
            "correct": stats["correct"],
            "micro": stats["micro"],
            "known_topics": len({x for x, _ in predictions if x in truth}),
            "extra_predictions": sum(x not in truth for x, _ in predictions),
            "contradiction": binary_score(truth, predictions),
            "uncertainty_flags": adjusted,
            "new_pairs_without_archived_answers": len(items.keys() - original.keys()),
        }

    print(
        json.dumps(
            {
                "scope": "Offline development replay of archived claims and verdicts. No new model calls.",
                "claims": len(claims),
                "baseline": measure(original, False),
                "replay": measure(kept, True),
                "matching_seconds": times,
                "median_matching_seconds": median(times),
                "scope_of_token_count": "o200k_base on assessment DATA JSON only, both roles. Excludes instructions, extraction, reasoning and model outputs.",
                "original_assessment_data_tokens": before,
                "repacked_assessment_data_tokens": after,
                "data_reduction_percent": round(100 * (before - after) / before, 2),
                "original_assessment_calls": len(rows),
                "planned_assessment_calls": calls,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
