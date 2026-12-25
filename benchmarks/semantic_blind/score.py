"""Score cross-document candidate generation against frozen pair labels."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def rows(name):
    return [line.split("|") for line in (HERE / name).read_text(encoding="utf-8").splitlines() if line]


def fixture():
    claims, relevant = [], set()
    for i, row in enumerate(rows("cases.tsv") + rows("distractors.tsv")):
        domain, topic_a, quote_a, topic_b, quote_b = row
        pair = []
        for side, topic, quote in (("a", topic_a, quote_a), ("b", topic_b, quote_b)):
            claim = {"doc": f"{domain}-{side}", "ref": f"{domain}-{side}#{i}",
                     "topic": topic, "quote": quote}
            claims.append(claim)
            pair.append(claim["ref"])
        if i < len(rows("cases.tsv")):
            relevant.add(tuple(sorted(pair)))
    return claims, relevant


def load_match(baseline):
    if baseline:
        source = subprocess.check_output(
            ["git", "show", f"{baseline}:claimscope/matching.py"], cwd=ROOT, text=True
        )
        namespace = {"__name__": "frozen_matching"}
        exec(compile(source, "frozen_matching.py", "exec"), namespace)  # noqa: S102
        return namespace["match"]
    sys.path.insert(0, str(ROOT))
    from claimscope.matching import match
    return match


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", help="Git revision of matching.py")
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args()
    claims, relevant = fixture()
    pairs = load_match(args.baseline)(claims)
    predicted = {tuple(sorted((a["ref"], b["ref"]))) for a, b in pairs}
    tp = len(predicted & relevant)
    precision = tp / len(predicted) if predicted else 0
    recall = tp / len(relevant) if relevant else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    print(f"claims={len(claims)} relevant={len(relevant)} predicted={len(predicted)} "
          f"TP={tp} FP={len(predicted-relevant)} FN={len(relevant-predicted)}")
    print(f"precision={precision:.3f} recall={recall:.3f} F1={f1:.3f}")
    if args.errors:
        by_ref = {c["ref"]: c for c in claims}
        for label, errors in (("FP", predicted-relevant), ("FN", relevant-predicted)):
            for a, b in sorted(errors):
                print(label, by_ref[a]["topic"], "|", by_ref[b]["topic"])


if __name__ == "__main__":
    main()
