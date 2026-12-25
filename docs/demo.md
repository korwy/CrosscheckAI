# Five-minute presentation

## 0:00–0:45 · Problem and topology

Explain why two policies can disagree about the same topic. Show the workflow DAG in [architecture](architecture.md). The coordinator owns state, workers extract and compare, and a separate worker verifies evidence.

## 0:45–2:00 · Analyze and review

Start the local mock app using the [runbook](runbook.md). Confirm that the page says Local mock and upload the two TXT files in `datasets/smoke/`. Start analysis, inspect a finding and its quotations, and request review. Approve or reject each finding, then download the report. Reopen the saved run to show persisted decisions. The mock provider keeps the presentation reproducible. The Codex provider sends excerpts to the signed-in model service.

## 2:00–3:00 · Enforcement and recovery

Show a blocked provider invocation and its exit code.

```bash
printf '%s' '{"argv":["rm"],"cwd":"/"}' | uv run python claimscope/hooks/pre_tool_use.py
echo $?
```

The exit code should be 2. Run the process-crash test to demonstrate checkpoint recovery without repeating a completed task.

```bash
uv run pytest -q tests/test_runtime.py::test_process_crash_recovers_committed_task
```

## 3:00–4:00 · Operational measurements

Show the run's elapsed time, critical path, branch slack and observed token usage in the metrics panel. Mock calls consume no model tokens. Explain that estimated charges and in-flight reservations are separate from observed usage. Show the benchmark report and its provider, dataset, precision, recall and F1.

## 4:00–5:00 · Verification and limitations

Run `uv run pytest -q` and point to the [engineering evidence](engineering-evidence.md). Explain the limitations of topic matching, synthetic mock results and model judgments. A live analysis requires a signed-in Codex CLI with access to the configured model.
