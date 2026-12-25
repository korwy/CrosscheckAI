# Semantic retrieval validation

## Frozen challenge set

At 252f460, `uv run --locked python benchmarks/semantic_blind/score.py`
returned 18 true positives, 21 false positives and 22 false negatives.
Precision was 0.462, recall 0.450 and F1 0.456. The historical matcher
scored 0.050, 0.025 and 0.033 respectively. The challenge contains 114
claims and 40 labeled pairs. It includes cross-language and scope changes.
The [label audit](../benchmarks/semantic_blind/EVALUATION.md) identifies
plausible cross-row comparisons excluded from the gold labels. Repeated
generic topics also produce candidates for distinct entities and scopes.
These figures measure agreement with a small hand-labeled set.

The full set returned 18 true positives, 21 false positives and 22 false
negatives. Recall of 45.0% means 18 of 40 labeled relevant pairs reached
comparison. Precision of 46.2% means 18 of 39 retrieved pairs were labeled
relevant. F1 of 45.6% is their harmonic mean. These are candidate retrieval
metrics. They do not measure final contradiction judgments or predict a grade.

## English-only subset

English-language documents are the supported target. Multilingual tests
are exploratory. We also scored a subset containing only rows with English
topics and quotations on both sides. Retain 1-based rows 1–30 of
`cases.tsv` and 1–11 and 17 of `distractors.tsv`. Exclude rows 31–40 of `cases.tsv` and
12–16 of `distractors.tsv`, including mixed-language rows. Keep the original labels and
score all cross-document combinations among the retained claims.

The subset contains 84 claims, 30 labeled relevant pairs and 33 retrieved
pairs. It returned 20 true positives, 13 false positives and 10 false
negatives. Precision was 60.6%, recall 66.7% and F1 63.5%. The cached
pinned MiniLM encoder was available. Removing mixed-language rows also
changes the candidate pool and nearest neighbors. This small, selected
subset excludes difficult cases and cannot establish production accuracy.
The full-set figures remain important.

Reproduce the subset with the existing scorer and cached encoder. The
following command runs locally without downloads.

```sh
UV_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --locked python - <<'PYCODE'
import importlib.util
spec = importlib.util.spec_from_file_location("score", "benchmarks/semantic_blind/score.py")
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)
from claimscope.embeddings import encoder
assert encoder() is not None
claims, gold = score.fixture()
keep = set(range(0, 30)) | set(range(40, 51)) | {56}
claims = [c for c in claims if int(c["ref"].split("#")[-1]) in keep]
refs = {c["ref"] for c in claims}
gold = {pair for pair in gold if set(pair) <= refs}
pred = {tuple(sorted((a["ref"], b["ref"]))) for a, b in score.load_match(False)(claims)}
tp, fp, fn = len(pred & gold), len(pred - gold), len(gold - pred)
precision, recall = tp / (tp + fp), tp / (tp + fn)
print(len(claims), len(gold), len(pred), tp, fp, fn)
print(precision, recall, 2 * precision * recall / (precision + recall))
PYCODE
```

## NIST full-document mock

The hash-pinned 80- and 129-page originals completed with coverage marked
complete, no warnings, 51 tasks and 77 findings. The mock labeled 74
ambiguous and 3 consistent. This checks ingestion and execution, and
provides no independent measure of semantic accuracy.

```sh
uv run --locked python scripts/nist_regression.py --originals /tmp/claimscope-longdocs-955WRn --output /tmp/claimscope-semantic-mock-BZKgqL
```

## One live excerpt run

The parallel Codex run used the old excerpt (original pages 24–25) and
the new excerpt (original page 25). It reached review with coverage complete
and no warnings. All five tasks completed on their first attempt. Four
calls were made to Codex, for two extractions, comparison and verification.
The local match task made no model call. No repair was needed.

Observed usage was 64,555 tokens, including 59,709 input and 4,846 output.
Estimated usage was zero. Elapsed time was 62.911 seconds and critical-path
time was 62.866 seconds. The 21 findings comprised 8 scope differences,
6 version differences, 5 consistent and 2 ambiguous. All 42 quotations
matched the mapped original PDF page after whitespace normalization. This
checks citation provenance, including cases where a pair is semantically weak.

The independent [NIST notes](nist-results.md) identify four password themes.

- Minimum length recovered the old subscriber-chosen minimum of 8 and
  randomly assigned minimum of 6, alongside the new single-factor minimum
  of 15 and MFA-only minimum of 8. Scope-difference labels appropriately
  caution against treating these as direct contradictions. The cross-scope
  combinations add noise and omit some distinctions within each version.
- Composition recovered the move from SHOULD NOT to SHALL NOT impose
  additional rules. Multiple version-difference findings repeat the same
  substantive change. The modal change strengthens the prohibition.
- Periodic changes recovered the move from SHOULD NOT require arbitrary
  changes to SHALL NOT require periodic changes. The findings label this a
  version difference.
- Compromise recovered the retained SHALL requirement to force a change
  when compromise is evidenced. The consistent label reflects corroboration.

Other consistent pairs cover Unicode acceptance, ASCII and space acceptance,
code-point counting and unauthenticated hints. A title comparison and
selection-guidance versus selection-rule pairs add little substantive value.
The run improves on the earlier excerpt run in the four reviewed themes,
but does not establish exhaustive extraction or general classification
accuracy. This is one live run with variable model output.

```sh
uv run --locked claimscope analyze /tmp/claimscope-longdocs-955WRn/NIST-800-63B-2017-excerpt.pdf /tmp/claimscope-longdocs-955WRn/NIST-800-63B-4-2025-excerpt.pdf --provider codex --mode parallel --max-attempts 2 --max-calls 5 --task-timeout 210 --work /tmp/claimscope-semantic-live-F60acQ/run
```

Raw output is retained at `/tmp/claimscope-semantic-live-F60acQ/live.json`.

## Checks

After correcting two Ruff issues in the blind scorer, `bash scripts/check.sh`
passed all 69 tests, Ruff, mypy and the wheel build. Five dependency
deprecation warnings remain in the test output. The scorer still returned
18 true positives, 21 false positives and 22 false negatives, and the
historical baseline remained unchanged.
