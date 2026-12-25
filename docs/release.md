# Release verification

The revised build passed 140 tests with no skips on Linux. The two previously skipped MiniLM tests ran with a pinned encoder. Ruff, mypy and a wheel build passed. See the [verification log](../evidence/verification.txt). For setup and operating limits see the [runbook](runbook.md).

## Controls and checks

| Risk | Current behavior | How to verify |
|---|---|---|
| Invalid output or misleading recovery advice | Validation distinguishes invalid references, malformed output, configuration problems and temporary failures. Only transient failures qualify for automatic retry. | See [regression tests](../tests/test_release.py) and the [recovery procedure](runbook.md). |
| Incomplete coverage | Invalid evidence and unresolved coverage warnings block export, including in single mode. A valid empty result does not imply a missing section. | Run the tests and inspect the status of the archived single run in a working copy. |
| Unsafe approval or export | The application checks completion and binds decisions to the reviewed evidence and assessment. The Stop guard checks coverage, warnings and decisions separately. | [Application tests](../tests/test_ui_coverage.py) and [campus export](../evidence/campus-report.json). |
| Unbounded delegation | Workers cannot delegate. The usual path has three stages. A repair and topic alignment can add one stage each. | See the [operating limits](runbook.md) and [workflow](architecture.md). |
| Platform differences | The workspace lock uses fcntl on POSIX and msvcrt on Windows. | Tests exercise the Windows branch through simulation. Native Windows execution is unverified. |
| Missing proof of export | With two campus fixtures, the application blocked export before each of four simulated approvals and then offered the JSON report. | Run the demo script below. The Google recording on slide 19 ends with open decisions. Slide 20 uses the separate campus example. |

## Reproduce from the project directory

    uv sync --locked --all-groups
    uv run --locked --all-groups python scripts/verify_release.py
    uv run --locked python scripts/demo_report.py
    uv run --locked --with tiktoken python -m benchmarks.replay
    uv run --locked python -m benchmarks.run --dataset datasets/multi100 --together --repeats 3 --modes single parallel --max-tasks 512 --max-calls 512 --output local-mock.json
    uv run --locked python -m benchmarks.semantic_blind.score

Run in a disposable copy to preserve supplied timings. Uncached packages, the pinned MiniLM model and the token encoding require internet access on first use. These checks use local data and simulated providers. They do not call the live Codex model. The Streamlit test uses AppTest. A live browser session was outside this verification.

## Model runs and local experiments

The historical live Multi100 trial used 175,206 tokens for 37 correct classifications with one agent (4,735 tokens per correct result) and 1,331,281 for 92 with parallel workers (14,470 per correct result). The parallel trial caught all 40 contradictions but also proposed 51 extra pairs. Each configuration ran once. The single trial has source warnings and its score describes intermediate predictions only.

[Offline replay](../evidence/replay.json) used 5,277 archived claims and saved assessments from that parallel trial. Subject filtering and local uncertainty checks reduced 151 pairs to 100, preserved all 40 contradictions, and marked eight uncertain examples as ambiguous. The labels matched all 100 known cases on this development set. We used these examples to refine the rules. Independent evaluation is still needed. Matching alone took a median of 7.36 seconds over three local passes.

Compact JSON and shared context windows reduced the comparison and verification DATA fields from 206,930 to 75,754 tokens (63.39%, o200k_base). Both plans used 30 assessment calls. The count excludes extraction, instructions, reasoning and outputs. Total usage and monetary savings require a new live run.

[Mock benchmark](../evidence/mock-multi100.json) used the same synthetic templates. All three repetitions per mode matched all 100 labels. Median elapsed time was about 0.37 seconds for single and 1.42 for parallel. First runs were slower due to setup and caching. These timings measure local processing only.

[Separate multilingual retrieval test](../evidence/independent-retrieval.txt) found 18 of 40 relevant pairs, missed 22 and proposed 21 irrelevant pairs. F1 was 0.456. This measures candidate retrieval on harder material. A reviewer cannot evaluate a relevant pair that retrieval missed. Use English text and spot-check high-priority source sections.

The SQLite files in evidence/archive are historical inputs for analysis. The video and the original benchmark reports also predate the fixes. The latest verification did not repeat paid or account-backed model calls.
