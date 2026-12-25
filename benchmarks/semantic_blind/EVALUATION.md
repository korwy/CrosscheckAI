# Frozen evaluation

At commit bbeb66b (matcher as present at 6db2d8f), the frozen scorer returned
the following results. Both runs used the same 114 claims and 40 labeled pairs.

| Matcher | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| d1e72b2 | 1 | 19 | 39 | 0.050 | 0.025 | 0.033 |
| Working tree | 1 | 19 | 39 | 0.050 | 0.025 | 0.033 |

Commands

    .venv/bin/python benchmarks/semantic_blind/score.py --baseline d1e72b2 --errors
    .venv/bin/python benchmarks/semantic_blind/score.py --errors

The only labeled hit was full-time annual leave. Misses include lodging
reimbursement, exam resits, Turkish/English appeal deadlines and backup
frequency. False positives include final retakes versus repeating a course,
idle versus absolute session expiry, and retry count versus concurrency.

## Gold-label audit

The frozen labels assume only corresponding rows are relevant. This is an
imperfect proxy for semantic relevance across the full cross-product.
For example, Bristol versus London dispute venues plausibly warrants
comparison, although the London claim was placed in a distractor row.
Annual leave claims for full-time, unspecified and part-time staff can
also warrant comparison to identify scope differences. Other generic repeated
topics omit entity qualifiers, including upload size and batch size. These
cases make the reported precision and recall sensitive to interpretation.
The labels remain frozen. The figures measure agreement with this labeling,
and should not be treated as definitive semantic accuracy.

## Full NIST documents

The offline replay completed with state `review`, 51 tasks, 54 findings,
and zero failed tasks. The two original PDF SHA-256 hashes matched the
pinned sources in scripts/nist_regression.py. No model calls or downloads
were used. Mock findings are not independently validated conclusions.

    .venv/bin/python scripts/nist_regression.py --originals /tmp/claimscope-longdocs-955WRn --output /tmp/claimscope-blind-nist-replay

The retained result is /tmp/claimscope-blind-nist-replay/result.json.
