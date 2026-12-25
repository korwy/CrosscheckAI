# NIST validation results

## Scope and reproduction

The full SP 800-63B and SP 800-63B-4 PDFs were checked against the
SHA-256 pins and page counts in `scripts/nist_regression.py`. The originals
remain outside the repository. See [fixture notes](../datasets/nist/README.md)
for source URLs and the independent expectations recorded before this run.

The full-document offline command was

```sh
uv run --locked python scripts/nist_regression.py --originals /tmp/claimscope-longdocs-955WRn --output /tmp/nist-final-DM8GMe/mock
```

It ingested 80 and 129 pages, 209 total, in 20 and 26 extraction chunks.
The run reached review with all 55 tasks done and 155 findings. The mock
produced 152 ambiguous and 3 consistent findings. This checks ingestion and
execution coverage, not semantic accuracy. After the matching change the full
mock again completed 55 tasks and 155 findings, with coverage marked complete.
`bash scripts/check.sh` passed 62 tests, Ruff, mypy and the wheel build.

## One live excerpt run

The earlier parallel excerpt run failed with an invalid source span selection.
Its failure retained an estimated token charge. The final run used the same
original excerpt files and a fresh workspace:

```sh
uv run --locked claimscope analyze /tmp/claimscope-longdocs-955WRn/NIST-800-63B-2017-excerpt.pdf /tmp/claimscope-longdocs-955WRn/NIST-800-63B-4-2025-excerpt.pdf --provider codex --mode parallel --max-attempts 2 --max-calls 5 --task-timeout 210 --work /tmp/nist-live-final-bg0pFF/run
```

Raw JSON is at `/tmp/nist-final-DM8GMe/live.json`. The run reached review
with 2 initial extraction calls, 1 targeted repair, 1 comparison and 1 verification.
The initial old-document extraction had four invalid spans across both pages.
The repair left one invalid span on old excerpt page 1. Coverage remained
incomplete. The report gate denied export with a permission error requiring
verified findings and completed human review. Incomplete coverage also prevents
approval. No invocation was repeated after the five-call run.
The local match task also completed. Observed usage was 80,614 tokens
(73,489 input and 7,125 output), with zero estimated tokens. Elapsed time
was 100.125 seconds. The 25 findings comprised 18 insufficient-evidence,
6 version-difference and 1 consistent labels.

All 50 quotations were checked against the mapped physical pages of the
pinned originals. The excerpt page mapping is old pages 24–25 and new page 25.
Provenance success does not establish that the paired properties are relevant.

## Comparison with independent notes

The version-identifier pair correctly distinguishes 800-63B from 800-63B-4.
The Unicode code-point counting pair correctly identifies continuity.
Several other findings pair titles, dates and identifiers as if they were
comparable properties. Their insufficient-evidence explanations acknowledge
the mismatch, but these pairs add little value.

The live findings omitted the key password minimum comparison, including the
new 15-character single-factor and 8-character MFA-only scopes and the old
8-character subscriber-chosen and 6-character assigned scopes. It also omitted
the change from SHOULD NOT to SHALL NOT for composition rules and periodic
changes, and the retained SHALL requirement to change a compromised secret.
Thus the live run demonstrates successful execution and source provenance
with limited substantive coverage. No live full-document comparison was run.
The separate table fixture checks flattened table text offline.

## Offline candidate replay

The saved extraction results already contained evidence for the four password
areas. A read-only replay of the 122 distinct extracted claims through the old
and new matchers produced 25 and 19 candidate pairs respectively. The old
matcher paired none of the four reviewed areas. The new matcher paired 8
minimum-length, 4 composition, 1 periodic-change and 1 compromise-change
candidate. The other 5 candidates covered Unicode counting or publication
metadata. The minimum candidates include differing scopes, including randomly
assigned secrets and MFA-only passwords, which require careful interpretation.

These counts come from reviewing topic names for the four areas and counting
cross-document pairs with the same reviewed area after the matcher's quote
deduplication. The saved live classifications remain unchanged. No new model
calls were made for this replay, so candidate recovery does not establish
classification accuracy or resolve incomplete extraction coverage.
