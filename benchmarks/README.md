# Benchmarking

Run the deterministic baseline from the repository root with

```sh
uv run python -m benchmarks.run --provider mock --dataset datasets
```

Run a live Codex evaluation on the small subset with

```sh
uv run python -m benchmarks.run --provider codex --dataset datasets/smoke --repeats 3 --output .claimscope/smoke.json
```

Each mode evaluates each document pair independently. The truth file is used
only for scoring and is never included in worker inputs. Topic headings identify
the synthetic cases. Missing predictions count as false negatives, wrong labels
as a false positive and a false negative, and duplicates as false positives.
Contradiction scores treat the other five labels as negatives. Timing includes
orchestration overhead. Critical path estimates use measured task durations
and dependency edges. Token totals are reported by the provider.

The mock provider uses deterministic rules tailored to the synthetic format.
Its scores measure the fixture and pipeline, and do not estimate real-world
model accuracy. Live results can vary between runs. Results in this directory
use only fictional documents.

Use `--pair-workers 2` to evaluate up to two independent document pairs at
once. This changes resource contention and should be recorded when comparing
elapsed times. Only verified findings are scored. Failed runs and unverified
findings remain visible in the per-pair records, with missing cases counted as
false negatives.

The recorded live smoke results predate the current retry policy and include
failed extraction attempts. They use provider-reported total tokens from the
legacy accounting format. The full evaluation records observed and estimated
tokens separately. The live provider was `gpt-6-luna` with the local Codex CLI.
