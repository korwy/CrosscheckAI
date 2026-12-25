# Blind semantic candidate benchmark

The frozen cases contain short extractor-style topics and assertions across policy,
education, employment, legal and technical documents, including Turkish and
English. Each domain has two documents. All claims are passed together, so the
candidate generator must handle the full cross-document combinations.

A relevant pair concerns the same entity and property and warrants comparison,
even if its values, polarity or applicability conflict. Rows in cases.tsv are
positive pairs. Rows in distractors.tsv supply unrelated claims on either side.
Each claim is distinct and cross-row combinations are considered irrelevant.
The short topics and quoted assertions are the only semantic inputs available
to the matcher, along with document and section identifiers.

Run from the repository root with Python 3.

    python3 benchmarks/semantic_blind/score.py --baseline d1e72b2
    python3 benchmarks/semantic_blind/score.py --errors

The first command loads the historical matcher from Git. The second evaluates
the working-tree matcher and lists errors. Metrics are micro-averaged over
unique cross-document pairs. This is a small hand-labeled challenge set and
does not estimate production prevalence.
