# Accuracy work

## Evidence and changes

The saved source-span live evaluation recorded 49/60 sequential and 50/60
parallel correct, with no scored false positives. Missing ambiguous and
insufficient-evidence cases accounted for the gap. The campus pair had 8/10
in both modes. Read-only inspection of the saved campus extraction found
17 claims and eight matched pairs. Lighting and heating were absent from
one side each. Both assessment stages agreed on all eight emitted pairs.
This points to extraction coverage as a useful first target.

The extraction prompt now asks workers to review every section and include
uncertainty and explicit gaps. Canonical topics are requested in English
across languages, with scope and version retained in the source quotation.
Comparison instructions distinguish applicability, versions, missing facts,
ambiguity and incompatible claims. Local provenance checks reject quotations
that cut through words. Topic matching handles the Turkish dotted capital I.
No additional provider calls or schema changes were introduced.

## Deterministic checks

The frozen [challenge pairs](../datasets/accuracy-holdout/pairs.json) include
English and Turkish, nearby numbers, scope, versions, missing evidence,
duplicates and instruction-like text. Fifteen distinct topics remain after
removing the repeated capacity example. The offline classifier was run on
the same 15 pairs before and after the change.

| Offline result | Before | After |
| --- | ---: | ---: |
| Correct labels | 9/15 | 12/15 |
| Contradiction true positives | 3 | 2 |
| Contradiction false positives | 6 | 0 |
| Contradiction false negatives | 0 | 1 |

The conservative fallback recognizes explicit scope, version, missing evidence
and directly opposed assertions. It reduces false contradictions at the cost of
recall. The offline classifier does not translate or reliably infer semantic
scope and versions. These figures measure deterministic rules on authored
examples and do not estimate model accuracy. Replaying the saved campus
extractions through the old and new matchers produced eight pairs in both
cases. Missing claims cannot be recovered by matching alone.

Run `uv run python tests/test_accuracy.py` to reproduce the current holdout
scores. The original synthetic benchmark scored 60/60 with the mock provider
in sequential mode before and after this refinement. This fixture result is
separate from model accuracy.

Run the regression suite with `uv run pytest`, `uv run ruff check claimscope tests`
and `uv run mypy claimscope`. The full suite also exercises provider boundaries
without invoking a live model.

## Targeted live comparison

With authorization for model usage, run the following in a fresh workspace.

```sh
uv run claimscope analyze datasets/campus-1.txt datasets/campus-2.txt --mode sequential --provider codex --work .claimscope/runs/accuracy-campus-sequential --max-attempts 1 --max-calls 4
```

Compare verified findings against the ten campus topics in
`datasets/truth.json`, especially Lighting and Heating. The earlier
source-span sequential and parallel runs each yielded 8/10 for this pair.
The command limits attempts to four provider calls. Results can vary between
runs. The timed-out verification was subsequently resumed as described below.

## Phase E live run

One parallel run was performed with the existing local Codex login and
synthetic campus documents. It used `--max-attempts 1 --max-calls 4` and
a fresh workspace. Both extraction calls and the comparison call completed.
The independent verification call timed out after 120 seconds. The run
therefore failed and produced zero verified findings.

| Measure | Result |
| --- | --- |
| Comparison labels matching truth | 10/10 |
| Lighting | AMBIGUOUS, correct |
| Heating | INSUFFICIENT_EVIDENCE, correct |
| Verified correct findings | 0/10 |
| Provider attempts | 4 |
| Observed input tokens | 35,771 |
| Observed output tokens | 1,050 |
| Estimated tokens for timed-out call | 73,644 |
| Elapsed seconds | 128.674 |

The comparison labels are provisional and cannot establish a verified
accuracy improvement. The earlier 8/10 result was verified and came from a
single run per mode. One run per revision cannot separate prompt effects
from model variation. No retry was made.

The command used was

```sh
uv run claimscope analyze datasets/campus-1.txt datasets/campus-2.txt --mode parallel --provider codex --work .claimscope/runs/accuracy-campus-parallel-phase-e --max-attempts 1 --max-calls 4
```

## Phase F recovery

The same workspace was resumed after confirming two extraction tasks and
the comparison were done and the verification had failed once. Only the
verification was invoked again. The resumed run reached review state with
all ten findings verified and matching the frozen campus truth, including
Lighting (AMBIGUOUS) and Heating (INSUFFICIENT_EVIDENCE).

| Measure | Cumulative result |
| --- | --- |
| Verified correct findings | 10/10 |
| Provider attempts | 5, including one timeout |
| Observed input tokens | 48,390 |
| Observed output tokens | 1,578 |
| Observed tokens | 49,968 |
| Estimated tokens for timed-out call | 73,644 |
| Total accounted tokens | 123,612 |
| Elapsed seconds across both runs | 142.215 |

The recovery command was

```sh
uv run claimscope analyze datasets/campus-1.txt datasets/campus-2.txt --mode parallel --provider codex --work .claimscope/runs/accuracy-campus-parallel-phase-e --max-attempts 1 --max-calls 5 --task-timeout 200
```

The successful verification used the existing comparison and extracted
claims. This is one recovered run, and the timeout remains part of its cost
and reliability record.
