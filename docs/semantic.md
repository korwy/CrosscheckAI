# Candidate matching

English-language documents are the supported target. Multilingual examples are exploratory probes and do not establish a multilingual requirement or guarantee. Parallel Codex orchestration is the primary workflow, with single and sequential modes used as benchmark baselines. Local MiniLM helps retrieve candidate pairs for comparison.

The frozen cross-domain set in `tests/test_semantic.py` measures whether a pair
is sent for comparison, not whether it contradicts. It includes metadata,
near matches, differing bounds, units, and multilingual paraphrases. Each
case is an isolated cross-document pair. Precision is TP / (TP + FP), recall
is TP / (TP + FN).

## Baseline

The original matcher returns 6 true positives, 3 false positives, 10 false
negatives and 11 true negatives on 30 cases. Precision is 66.7% and recall
is 37.5%. This small hand-authored set is a development set and cannot
establish performance on unseen documents.

## Normalized matching

The matcher first uses a small offline vocabulary of common property expressions
and multilingual equivalents, plus phrase normalization and shared entity
anchors. It rejects incompatible bounds and property types. Original quotes
and references remain unchanged. Extraction guidance requests consistent
English topic names while keeping scope and version in the evidence.

On the same frozen set the matcher returns 16 true positives, 0 false
positives, 0 false negatives and 14 true negatives. Precision and recall
are both 100%. These results reflect development-set tuning and are not
an estimate of production accuracy. The vocabulary covers only a limited
set of expressions, and lexical matching can miss unfamiliar synonyms
or conflate similarly named entities. The matcher does not determine
whether a pair contradicts. It makes no network calls.

## Cached NIST replay

A read-only replay of the 136 extracted claims in the cached NIST run
produced 19 baseline candidates and 22 normalized candidates. All 19
baseline pairs were retained. The three additions concern blocklist
rejection guidance, space acceptance, and Unicode acceptance. These are
retrieval counts, not independently verified relevance labels. In particular,
guidance after rejection and rejection itself may need different treatment
during comparison. No provider calls were made.

## Local embeddings

When the pinned all-MiniLM-L6-v2 snapshot is present in the standard
Hugging Face cache, candidate retrieval also uses its 384-dimensional
sentence embeddings. The NumPy encoder loads safetensors and the tokenizer
locally. It uses mean pooling and L2 normalization. No model is downloaded
or network request made at runtime. The vocabulary and exact matching
continue to work when the snapshot is absent or cannot be loaded.

The snapshot revision is `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.
To provision it explicitly, use the Hugging Face CLI with network access.

```sh
uv run hf download sentence-transformers/all-MiniLM-L6-v2 \
  model.safetensors tokenizer.json \
  --revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41
```

Set `CLAIMSCOPE_EMBEDDINGS=off` before starting the process to disable
embeddings. Results may differ when the model is absent. Retrieval compares
topics and up to 320 characters of their quotations. It uses reciprocal
neighbors within each target document, a minimum contextual cosine of 0.70,
and a 0.035 margin from the best candidate. Topic similarity and lexical
aliases provide additional candidates. Property, bounds, metadata and
context checks filter candidates. Generic headings receive stricter checks
for shared source entities. A compact Turkish vocabulary supports some
cross-language property names. English embeddings have limited Turkish
coverage.

Encoding is batched and capped at 512 claims or unique topics per pass.
A bounded in-memory cache holds up to 2,048 vectors. Larger sets and missing
models fall back to lexical matching. Source quotations remain unchanged.
Embeddings can conflate related properties and cannot establish contradictions.

## Context refinement results

The frozen set remains at 16 TP, 0 FP, 0 FN and 14 TN. On six additional
hand-authored generic-heading examples, the previous matcher returned 3 TP
and 3 FP. The contextual matcher returned 3 TP and 3 TN. This small set is
illustrative, and cannot establish performance on unseen documents.

The read-only NIST replay of 136 claims returned 23 candidates versus 22
before contextual refinement. All 22 were retained. The added pair concerns
password hint accessibility. Candidate counts do not establish relevance.
No provider calls were made.

See the [semantic retrieval results](semantic-results.md) for the frozen challenge set, an English-only subset and live excerpt validation.
