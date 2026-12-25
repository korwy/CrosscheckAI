# NIST password regression fixtures

Public NIST publications, retained here as small page subsets only.

* SP 800-63B (2017), https://doi.org/10.6028/NIST.SP.800-63b
  PDF: https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63b.pdf
* SP 800-63B-4 (2025), https://doi.org/10.6028/NIST.SP.800-63B-4
  PDF: https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63B-4.pdf

Physical PDF page numbers are one-based and differ from printed page numbers.
The two PDFs preserve physical pages 24–25 and 25 respectively. The page map
records original locations. `new-page-22.txt` is the PyMuPDF text extraction
of physical page 22, containing the non-normative AAL summary table.

## Independent comparison notes

These expectations were established by reading the source pages before
running the regression workflow.

* Old §5.1.1.1–2 requires eight characters for subscriber-chosen memorized
  secrets and six for randomly assigned secrets. New §3.1.1.2 requires 15
  for single-factor passwords and allows a minimum of eight for passwords
  used only as part of multi-factor authentication. The eight-character
  statements have different scopes. Do not equate assigned secrets with MFA.
* Old §5.1.1.2 says verifiers SHOULD NOT impose other composition rules.
  New §3.1.1.1–2 says other composition requirements SHALL NOT be imposed.
  This changes normative strength while retaining the general direction.
* Old §5.1.1.2 says verifiers SHOULD NOT require arbitrary changes and
  SHALL force a change on evidence of compromise. New §3.1.1.2 says SHALL
  NOT require periodic changes and SHALL force a change on evidence of
  compromise. The compromise exception remains.
* The new AAL summary table is non-normative. Text extraction can interleave
  column headings and entries. Its flattened lines alone cannot establish
  a password minimum or reliably bind a value to an AAL.
* References must retain document identity and physical page. A quotation
  assigned to the wrong page or altered to change a number must be rejected.

## Reproduction

Run `uv run pytest tests/test_nist.py` for the offline fixture tests.
Run `uv run python scripts/nist_regression.py --originals /path/to/originals`
with `old.pdf` and `new.pdf` in that directory for full-document ingestion
and mock comparison. Originals are hash-pinned and kept outside the repository.
Use `--fetch` to permit downloading missing originals from the URLs above.
Use `--output /path/to/output` to retain the mock run and recreated subsets.
No live model calls or reference answers are supplied to the provider.
