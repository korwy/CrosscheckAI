# Long-document scenario

## Purpose

This experiment tested whether one-pass analysis degrades on long documents compared with the parallel pipeline. Results are reported as measured, including results that do not favour the parallel pipeline.

## Dataset

`benchmarks/long_scenario/generate.py` (seed 456) writes `datasets/long/`. Two versions of a fictional community center handbook, 60 sections and about 124,000 characters each. Version 2 shares version 1's text except 30 planted test lines, placed in sections 2 to 59 (`positions.json`). Labels: 12 contradiction, 8 consistent, 4 scope difference, 4 version difference, 2 ambiguous.

## First attempt (independent filler, kept as `benchmarks/results/long-v1-*.json`)

An earlier generator drew the filler text of each version independently, so the two files shared almost no text. Single mode failed both times after about 63 seconds with an invalid structured response (0/30), with 300 s and 900 s timeouts, so the timeout was not the cause. Parallel mode completed 25 extraction tasks, then matching produced 7,631 candidate pairs and the run stopped at the 128-task limit before comparison, as the runbook limit intends. Neither mode produced a usable result, and the data did not represent a real revision.

## Final run

Commands (Codex CLI, GPT 6 Luna, one run each):

```sh
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/long --modes parallel --task-timeout 300 --max-workers 4 --max-tasks 256 --max-calls 256 --output benchmarks/results/long-parallel.json
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/long --modes single --task-timeout 900 --max-workers 4 --max-tasks 256 --max-calls 256 --output benchmarks/results/long-single.json
```

| Mode | Correct | Contradiction F1 | Wrong labels | Missing | Wall seconds | Dependency path seconds | Provider calls | Observed tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Single | 29/30 | 0.957 | 0 | 1 | 67.0 | 67.0 | 1 | 96,638 |
| Parallel | 18/30 | 0.737 | 0 | 12 | 507.3 | 171.2 | 27 | 513,406 |

In the parallel run the unchanged-claim filter removed 2,449 claims whose quotation appeared verbatim in both versions, leaving 18 candidate pairs for comparison and verification. All 18 judged pairs were labelled correctly. The 12 misses were planted pairs that the lexical candidate matcher did not pair, consistent with the candidate recall limit described in [semantic results](semantic-results.md).

## Interpretation

For two versions of one document, a single pass was more accurate, about 7.5 times faster and used about one fifth of the tokens. The long input did not degrade it. The parallel pipeline's errors came from candidate matching, not from judgment, and its cost is dominated by extracting claims from unchanged text. This supports routing a two-version comparison to the single pass and reserving the orchestrated pipeline for inputs that one call cannot handle, such as many documents or texts that share little wording, where the first attempt shows the single pass can fail. One synthetic pair and one run per mode do not establish general performance.
