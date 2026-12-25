"""Evaluate independent document pairs against fixed synthetic labels."""

import argparse
import json
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from claimscope.verification import LABELS


def score(truth: dict[str, str], predictions: list[tuple[str, str]]) -> dict:
    """Score one prediction per topic. Duplicate and unknown predictions count as false positives."""
    seen = set()
    confusion = Counter()
    true_positive = Counter()
    false_positive = Counter()
    false_negative = Counter()
    for topic, label in predictions:
        key = topic.casefold().strip()
        if key not in truth or key in seen:
            false_positive[label] += 1
            continue
        seen.add(key)
        expected = truth[key]
        confusion[(expected, label)] += 1
        if label == expected:
            true_positive[label] += 1
        else:
            false_positive[label] += 1
            false_negative[expected] += 1
    for topic, label in truth.items():
        if topic not in seen:
            false_negative[label] += 1
            confusion[(label, "MISSING")] += 1

    def measures(tp, fp, fn):
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}

    return {
        "support": len(truth),
        "correct": sum(true_positive.values()),
        "accuracy": round(sum(true_positive.values()) / len(truth), 4) if truth else 0,
        "micro": measures(
            sum(true_positive.values()), sum(false_positive.values()), sum(false_negative.values())
        ),
        "per_label": {
            label: measures(true_positive[label], false_positive[label], false_negative[label])
            for label in sorted(LABELS | set(false_positive))
        },
        "confusion": [
            {"expected": expected, "predicted": predicted, "count": count}
            for (expected, predicted), count in sorted(confusion.items())
        ],
    }


def binary_score(truth: dict[str, str], predictions: list[tuple[str, str]]) -> dict:
    """Score contradiction detection, with missing predictions treated as negative."""
    seen = set()
    tp = fp = 0
    for topic, label in predictions:
        key = topic.casefold().strip()
        if key in seen or key not in truth:
            fp += label == "CONTRADICTION"
            continue
        seen.add(key)
        if label == "CONTRADICTION":
            if truth[key] == "CONTRADICTION":
                tp += 1
            else:
                fp += 1
    fn = sum(label == "CONTRADICTION" for label in truth.values()) - tp
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def _topic(finding: dict, documents: dict[str, str]) -> str:
    """Resolve a prediction to a unique synthetic source heading."""
    for side in ("left", "right"):
        claim = finding.get(side, {})
        quote = " ".join(claim.get("quote", "").split())
        matches = set()
        for line in documents.get(claim.get("doc", ""), "").splitlines():
            heading, sep, _ = line.partition(":")
            normalized = " ".join(line.split())
            if sep and quote and (quote in normalized or normalized in quote):
                matches.add(heading.casefold().strip())
        if len(matches) == 1:
            return matches.pop()
    return "__unresolved__"


def efficiency(result):
    """Keep observed model costs separate from mock, blocked and estimated usage."""
    runs = result["runs"]
    tokens = sum(run["metrics"].get("observed_tokens", 0) for run in runs)
    correct = result["scores"]["correct"]
    return {
        "observed_tokens": tokens,
        "correct": correct,
        "observed_tokens_per_correct": round(tokens / correct, 2) if tokens and correct else None,
    }


def summarize_trials(result):
    from statistics import median

    for mode, trials in result["modes"].items():
        for t in trials:
            t["efficiency"] = efficiency(t)
        result.setdefault("summary", {})[mode] = {
            "repeats": len(trials),
            "median_elapsed_seconds": round(median(t["elapsed_seconds"] for t in trials), 3),
            "median_correct": median(t["scores"]["correct"] for t in trials),
        }
    return result


def evaluate_together(dataset, work, mode, provider, rows, options):
    """Analyze every document of the dataset in one run and score all labelled pairs."""
    from claimscope import runtime

    def key(a, b, topic):
        return "|".join(sorted((a, b))) + ":" + topic.casefold().strip()

    docs = sorted({r["left"] for r in rows} | {r["right"] for r in rows})
    truth = {key(r["left"], r["right"], r["topic"]): r["label"] for r in rows}
    paths = [dataset / d for d in docs]
    source = {p.name: p.read_text(encoding="utf-8") for p in paths}
    started = time.perf_counter()
    try:
        result = runtime.run(
            [str(p.resolve()) for p in paths], str(work), mode=mode, provider=provider, **options
        )
    except ValueError as exc:
        result = runtime.status(str(work))
        result["state"] = "failed"
        result["stopped_by"] = str(exc)
    findings = result.get("findings", [])
    predictions = [
        (key(f["left"]["doc"], f["right"]["doc"], _topic(f, source)), f["label"])
        for f in findings
        if f.get("verified")
    ]
    tasks = result.get("tasks", [])
    return {
        "scores": score(truth, predictions),
        "contradiction": binary_score(truth, predictions),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "runs": [
            {
                "documents": docs,
                "state": result.get("state"),
                "unverified_findings": sum(not f.get("verified") for f in findings),
                "provider_attempts": sum(t["attempts"] for t in tasks if t["kind"] != "match"),
                "errors": [t["error"] for t in tasks if t["status"] in ("failed", "blocked")],
                "metrics": result.get("metrics", {}),
                "stopped_by": result.get("stopped_by"),
            }
        ],
    }


def evaluate(
    dataset: Path,
    work: Path,
    modes: list[str],
    provider: str,
    repeats: int = 1,
    pair_workers: int = 1,
    task_timeout: int | None = None,
    max_workers: int | None = None,
    limits: dict | None = None,
    together: bool = False,
) -> dict:
    rows = json.loads((dataset / "truth.json").read_text(encoding="utf-8"))
    if together:
        options = dict(limits or {})
        if task_timeout is not None:
            options["task_timeout"] = task_timeout
        if max_workers is not None:
            options["max_workers"] = max_workers
        return {
            "provider": provider,
            "dataset": dataset.name,
            "together": True,
            "modes": {
                mode: [
                    evaluate_together(dataset, work / mode / str(r), mode, provider, rows, options)
                    for r in range(repeats)
                ]
                for mode in modes
            },
        }
    groups = {}
    for row in rows:
        groups.setdefault((row["left"], row["right"]), {})[row["topic"].casefold()] = row["label"]
    results = {}
    for mode in modes:
        repetitions = []
        for repeat in range(repeats):
            repetitions.append(
                evaluate_mode(
                    dataset,
                    work / mode / str(repeat),
                    mode,
                    provider,
                    groups,
                    pair_workers,
                    task_timeout,
                    max_workers,
                    limits,
                )
            )
        results[mode] = repetitions
    return {"provider": provider, "dataset": dataset.name, "modes": results}


def evaluate_mode(
    dataset,
    work,
    mode,
    provider,
    groups,
    pair_workers=1,
    task_timeout=None,
    max_workers=None,
    limits=None,
):
    from claimscope import runtime

    all_truth = {}
    predictions = []
    runs = []
    started = time.perf_counter()

    def run_pair(item):
        i, ((left, right), truth) = item
        paths = [dataset / left, dataset / right]
        source = {p.name: p.read_text(encoding="utf-8") for p in paths}
        options = {}
        if task_timeout is not None:
            options["task_timeout"] = task_timeout
        if max_workers is not None:
            options["max_workers"] = max_workers
        options.update(limits or {})
        try:
            result = runtime.run(
                [str(p.resolve()) for p in paths],
                str(work / str(i)),
                mode=mode,
                provider=provider,
                **options,
            )
        except ValueError as exc:
            # Record a run stopped by a configured limit instead of aborting the benchmark.
            result = runtime.status(str(work / str(i)))
            result["state"] = "failed"
            result["stopped_by"] = str(exc)
        return i, left, right, truth, source, result

    with ThreadPoolExecutor(max_workers=pair_workers) as pool:
        for i, left, right, truth, source, result in pool.map(run_pair, enumerate(groups.items())):
            for topic, label in truth.items():
                all_truth[f"{i}:{topic}"] = label
            findings = result.get("findings", [])
            for finding in findings:
                if finding.get("verified"):
                    predictions.append((f"{i}:{_topic(finding, source)}", finding["label"]))
            tasks = result.get("tasks", [])
            runs.append(
                {
                    "pair": [left, right],
                    "state": result.get("state"),
                    "unverified_findings": sum(not f.get("verified") for f in findings),
                    "provider_attempts": sum(t["attempts"] for t in tasks if t["kind"] != "match"),
                    "errors": [t["error"] for t in tasks if t["status"] in ("failed", "blocked")],
                    "metrics": result.get("metrics", {}),
                    "stopped_by": result.get("stopped_by"),
                }
            )
    return {
        "scores": score(all_truth, predictions),
        "contradiction": binary_score(all_truth, predictions),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "runs": runs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("datasets"))
    parser.add_argument("--work", type=Path, default=None)
    parser.add_argument("--provider", choices=["mock", "codex"], default="mock")
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=["single", "sequential", "parallel"],
        default=["single", "sequential", "parallel"],
    )
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--pair-workers", type=int, default=1)
    parser.add_argument("--task-timeout", type=int)
    parser.add_argument("--max-workers", type=int)
    parser.add_argument("--max-tasks", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument(
        "--together",
        action="store_true",
        help="Analyze all documents in one run instead of one run per labelled pair.",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    work = args.work or Path(".claimscope/benchmarks") / uuid.uuid4().hex[:12]
    if args.repeats < 1 or args.pair_workers < 1:
        parser.error("--repeats and --pair-workers must be positive")
    if (
        args.task_timeout is not None
        and args.task_timeout < 1
        or args.max_workers is not None
        and args.max_workers < 1
    ):
        parser.error("--task-timeout and --max-workers must be positive")
    result = evaluate(
        args.dataset,
        work,
        args.modes,
        args.provider,
        args.repeats,
        args.pair_workers,
        args.task_timeout,
        args.max_workers,
        {k: v for k, v in (("max_tasks", args.max_tasks), ("max_calls", args.max_calls)) if v},
        args.together,
    )
    output = json.dumps(summarize_trials(result), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
