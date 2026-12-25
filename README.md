# CrosscheckAI

CrosscheckAI compares claims across documents. A reviewer can open both source passages, inspect the proposed relationship and decide what to include in the exported JSON report.

This project was developed for SENG456, Agent Orchestration and Multimodal Systems. The Python supervisor assigns text to readers, matches related claims and sends each pair to Judge and Double-check in separate sessions. SQLite checkpoints let an interrupted run resume without repeating completed tasks.

## Recorded demo

[Watch or download the demo](demo/CrosscheckAI_Demo.mp4) (MP4, 3 min 27 s, silent). If the GitHub preview is unavailable, select **Download raw file**.

- **00:00** · The campus example shows how to compare two files and inspect the evidence.
- **01:43** · The Google document comparison shows a larger run. Some findings still need human review, so export remains locked.

The [completed campus report](evidence/campus-report.json) comes from a separate mock run with four simulated approvals.

## Try the campus example

Install Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). In the project directory, run the following commands.

```sh
uv sync --locked --all-groups
uv run --locked python scripts/demo_report.py
```

The script uses a local mock provider. It checks that export stays blocked before each of four simulated approvals, then prints a [sample JSON report](evidence/campus-report.json). No model account is needed for this example.

| Topic | First document | Second document | Expected label |
| --- | --- | --- | --- |
| Capacity | 120 seats | 100 seats | Contradiction |
| Opening | May 1, 2025 | 2025-05-01 | Consistent |
| Parking | Staff pay $40 | Students pay $20 | Scope difference |
| Access | 08:00 in version 1.0 | 09:00 in version 2.0 | Version difference |

To review the [campus files](datasets/smoke) yourself, start the Streamlit interface with the mock provider. Upload both text files, check each quotation and decide whether to approve or reject each finding.

**Windows PowerShell**

```powershell
$env:CROSSCHECKAI_PROVIDER = "mock"
uv run --locked claimscope ui
```

**macOS and Linux**

```sh
CROSSCHECKAI_PROVIDER=mock uv run --locked claimscope ui
```

## Project guide

- [Architecture and workflow](docs/architecture.md) explains how the workers coordinate.
- [Operating instructions](docs/runbook.md) covers retries, limits and human approval.
- [Release verification](docs/release.md) documents the tests and known limitations.
- [Benchmark results](benchmarks/REPORT.md) compare execution modes on labeled examples.
- [Archived Google comparison](work/google-plan.md) shows the critical path, task timings and token use.

The repository includes the source, tests, synthetic datasets, NIST regression fixtures, benchmark results and the Multi100 archives. The class slides, student report and original third-party demo documents are distributed separately.

## Live model setup

Open a fresh terminal so the mock setting is inactive. Install the Codex CLI and sign in with your ChatGPT account using `codex login`. Check that `codex` is available on your PATH. The default provider invokes the local CLI and requests GPT 6 Luna with high reasoning effort. Access depends on your account and available models. No API key is required.

```bash
uv sync --locked --all-groups
uv run --locked claimscope --help
uv run --locked claimscope ui
```

The browser opens the Streamlit workspace. Upload at least two PDF, DOCX or UTF-8 text files with unique filenames. Scanned PDFs require OCR before upload. The web app runs parallel tasks. Set the provider before launch using the [runbook](docs/runbook.md). Start analysis, inspect the evidence and approve, reject, or request review for each finding. Export becomes available after the review gate passes.

The Codex provider sends document excerpts to the model service under your signed-in account. Use documents you are authorized to share. Local run directories also contain source text and should be protected. The explicit `mock` provider runs locally for reproducible demonstrations and tests, with limited synthetic claim extraction.

## Headless usage

```bash
uv run --locked claimscope analyze datasets/smoke/campus-1.txt datasets/smoke/campus-2.txt --work .claimscope/runs/demo --provider mock --mode parallel
uv run claimscope status .claimscope/runs/demo
uv run claimscope decide .claimscope/runs/demo FINDING_ID approved
uv run claimscope report .claimscope/runs/demo --output report.json
```

Replace `FINDING_ID` with the ID from status and review each finding. Use `rejected` to reject a finding or `review` to flag it for additional review. Omit `--provider mock` for Codex. Re-run analyze with the same files, options and work directory to resume. Parallel Codex orchestration is the primary workflow. Use `--mode single` or `sequential` for benchmark baselines.

For a live Codex analysis, run the following after signing in.

```bash
uv run claimscope analyze datasets/smoke/campus-1.txt datasets/smoke/campus-2.txt --work .claimscope/runs/live --provider codex
```

## Verification

```bash
uv run --locked --all-groups python scripts/verify_release.py
```

The first verification downloads two public files for a pinned MiniLM model if missing, checks SHA-256, runs tests, Ruff, mypy with untyped function checks, and builds the wheel. It requires network access for uncached dependencies and model files. Ordinary analysis has no automatic model download. Use the same command in Windows PowerShell. The Windows lock branch has a simulated test. Native Windows execution remains unverified.

See [architecture](docs/architecture.md) for the workflow, persistence and governance, and [runbook](docs/runbook.md) for unattended operation and a demonstration. See [governance](docs/governance.md) for enforcement and recovery. See the [presentation script](docs/demo.md), [engineering evidence](docs/engineering-evidence.md), the [saved task plan](work/google-plan.md), the [benchmark report](benchmarks/REPORT.md), and the benchmark instructions in [dataset notes](datasets/README.md).

## Limitations

English-language documents are the supported target. Multilingual tests are exploratory and do not establish a multilingual requirement or guarantee. Candidate matching uses lexical rules and optional local MiniLM retrieval, which can miss related claims or pair unrelated ones. Evidence checks establish quotation provenance and structural validity; semantic judgments can still be wrong. The mock provider is intentionally limited to synthetic fixtures. Model calls have variable latency, availability and token usage. PDF extraction does not perform OCR. Review all findings before export.

See the [NIST validation results](docs/nist-results.md) for the full-document mock and live excerpt results.

See the [semantic retrieval results](docs/semantic-results.md) for the blind benchmark and fresh NIST validation.
