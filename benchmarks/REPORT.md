# Benchmark results

The evaluation uses six independent synthetic document pairs with ten labeled topics each. Each mode ran once over all six pairs. The initial run used two concurrent pairs and the source-span run used three. The latter also used a revised extraction prompt, so elapsed times are not a controlled comparison between revisions. Within each run, modes were executed in order.

| Run | Mode | Correct | Micro F1 | Contradiction F1 | Wall seconds | Calls | Observed tokens | Estimated tokens | Failed pairs |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Initial live | single | 60/60 | 1.000 | 1.000 | 65.9 | 6 | 75,324 | 0 | 0 |
| Initial live | sequential | 15/60 | 0.400 | 0.500 | 177.7 | 17 | 188,312 | 66,714 | 4 |
| Initial live | parallel | 11/60 | 0.297 | 0.400 | 142.7 | 17 | 189,472 | 66,550 | 4 |
| Source-span live | single | 60/60 | 1.000 | 1.000 | 44.7 | 6 | 77,500 | 0 | 0 |
| Source-span live | sequential | 49/60 | 0.899 | 1.000 | 198.2 | 26 | 292,745 | 138,932 | 0 |
| Source-span live | parallel | 50/60 | 0.909 | 1.000 | 182.4 | 26 | 293,001 | 138,940 | 0 |

## Smoke subset

The four-topic smoke subset was run three times per mode with one pair at a time. Earlier code retried some invalid responses. Each table entry lists the three independent runs in order.

| Mode | Correct | Contradiction F1 | Wall seconds |
|---|---|---|---|
| single | 4/4, 4/4, 4/4 | 1.0, 1.0, 1.0 | 12.1, 11.5, 11.4 |
| sequential | 4/4, 0/4, 4/4 | 1.0, 0, 1.0 | 36.4, 12.9, 27.7 |
| parallel | 4/4, 0/4, 4/4 | 1.0, 0, 1.0 | 23.7, 7.7, 15.0 |

## Interpretation and limitations

In the source-span run, sequential and parallel each found all 12 contradictions. Their missing cases were ambiguous or insufficient-evidence topics. Every emitted, scored label matched the ground truth. The two multi-stage modes each made 26 provider attempts, including retries.

The local mock scored 60/60 in all modes. Its rules target this fixture and do not estimate general model accuracy. The live runs used the local Codex CLI with GPT 6 Luna. Source-span selection reduces quotation transcription failures, although matching and model judgments can still miss claims. The initial live run includes extraction failures and timeouts. Missing or unverified findings count as missing predictions. Failed pairs can still contribute verified findings.

Wall time includes orchestration and concurrent pair execution. The recorded token estimates are conservative reservations for calls without reported usage. Observed tokens come from provider usage. The older smoke results contain legacy total-token accounting. Model availability, latency, concurrent load and output variation affect results. The small fictional dataset includes instruction-like text and does not establish performance on real documents.

Detailed per-label scores, errors, calls and critical-path measurements are in [initial live](results/live-full-baseline.json), [source-span live](results/live-full-spans.json), [smoke](results/live-smoke.json) and [mock](results/mock-full.json). See [benchmark instructions](README.md) for reproduction.
