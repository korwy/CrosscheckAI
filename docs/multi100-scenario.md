# Six documents with 100 facts

## Dataset

`benchmarks/multi100_scenario/generate.py` (seed 4560) writes `datasets/multi100/`. It uses the same six documents, vocabulary and filler style as the [six-document scenario](multi-scenario.md), at almost the same length (425,193 characters against 420,640). The only difference is the number of planted facts: 100 instead of 24. Each fact appears in exactly two documents, spread evenly over the 15 document pairs: 40 contradictions, 25 consistent, 15 scope differences, 12 version differences and 8 ambiguous.

The two modes ran one after the other, once each, with the Codex CLI and GPT 6 Luna:

```sh
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/multi100 --together --modes single --task-timeout 1800 --max-workers 4 --max-tasks 512 --max-calls 512 --output benchmarks/results/multi100-single.json
uv run --all-groups python -m benchmarks.run --provider codex --dataset datasets/multi100 --together --modes parallel --task-timeout 300 --max-workers 4 --max-tasks 512 --max-calls 512 --output benchmarks/results/multi100-parallel.json
```

## Results

| Mode | Correct of 100 | Contradictions found | False contradictions | Missing | Findings dropped for invalid quotes | Extra findings | Wall time | Dependency path | Provider calls | Observed tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Single | 37 | 17 of 40 | 2 | 60 | 18 of 99 | 1 | 292 s | 292 s | 1 | 175,206 |
| Parallel | 92 | 40 of 40 | 0 | 0 | 0 | 51 | 1,111 s | 500 s | 72 | 1,331,281 |

The single pass returned 99 findings. Eighteen of them cited source spans that do not exist and were dropped. Of the 100 planted facts it missed 60, among them 22 contradictions and 16 consistent pairs.

The parallel run labelled all 8 ambiguous facts as consistent, and those are its only errors. Its 51 extra findings are all scope differences between unrelated routine filler sentences. A reviewer would reject them. None of them is a contradiction.

## Trend across the three measured scenarios

| Scenario | Facts | Single | Parallel |
|---|---:|---:|---:|
| Two short demo documents | 4 | 4 of 4 | 4 of 4 |
| Six documents | 24 | 17 of 24 (71%) | 23 of 24 (96%) |
| Six documents, same length | 100 | 37 of 100 (37%) | 92 of 100 (92%) |

When the number of facts grows while the text length stays the same, the single pass falls from 71% to 37%. The parallel pipeline stays above 90%. The price is time and tokens: in the 100-fact scenario parallel took about 4 times longer and used about 8 times more tokens. These are single runs on synthetic data and model output varies between runs, so the exact figures are not general performance claims.

Document length has a separate, structural limit. A single pass must fit every document into one model request. The parallel pipeline reads parts of at most 12,000 characters, so the total input size is limited only by its task and budget caps. This was not measured here.
