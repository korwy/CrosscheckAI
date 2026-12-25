# Six-document scenario

## Dataset

`benchmarks/multi_scenario/generate.py` (seed 456) writes `datasets/multi/`: six related documents of a fictional community center (operations handbook, safety policy, membership terms, facilities guide, staff manual, visitor questions), 420,640 characters in total. Each document covers its own subject with its own vocabulary. Twenty-four planted facts each appear in exactly two documents, spread over different document pairs: 10 contradictions, 6 consistent, 3 scope differences, 3 version differences and 2 ambiguous.

All six documents are analyzed in one run (`--together`). Commands, one run each, Codex CLI with GPT 6 Luna:

```sh
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/multi --together --modes single --task-timeout 900 --max-workers 4 --max-tasks 256 --max-calls 256 --output benchmarks/results/multi-single-tolerant.json
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/multi --together --modes parallel --task-timeout 300 --max-workers 4 --max-tasks 256 --max-calls 256 --output benchmarks/results/multi-parallel.json
```

## Results

| Mode | Correct of 24 | Contradictions found | Wrong labels | Missing | Findings dropped for invalid quotes | Wall time | Dependency path | Provider calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Single, first run | 0 | 0 of 10 | 0 | 24 | whole result rejected | 60 s | 60 s | 1 | not reported |
| Single, tolerant | 17 | 7 of 10 | 0 | 7 | 5 | 85 s | 85 s | 1 | 161,475 |
| Parallel | 23 | 10 of 10 | 1 | 0 | 0 | 1,126 s | 440 s | 69 | 1,124,662 observed |

The first single run failed because at least one finding cited source spans outside its section ("Spans must be ordered within the selected section"), and single mode then rejected the whole result. Single mode was changed to drop only invalid findings, as extraction already does, and run again; the tolerant run is the fair baseline. It ran while the parallel run was in progress, which may have slowed the parallel run slightly.

The parallel run's one error labelled an ambiguous fact as consistent. It also produced 13 verified extra findings, all labelled scope difference, between unrelated routine sentences (for example "refund claim" and "overtime claim" notices). None was a false contradiction. A reviewer would reject them.

## Interpretation

With six documents in one request, the single pass missed 7 of 24 facts, including 3 contradictions, and could not cite valid evidence for 5 of its findings. The parallel pipeline, which reads one document part per worker, found 23 of 24 facts and every contradiction, with every quote verified. It took about 13 times longer in wall time and used about 7 times more tokens. Together with the two-document results in [long scenario](long-scenario.md), this supports a single pass for two versions of one document and the orchestrated pipeline for many documents. One synthetic set and one run per mode do not establish general performance, and model output varies between runs.
