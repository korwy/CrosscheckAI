# Engineering evidence

The following checks link implementation choices to test cases and archived measurements. Tests that simulate a Codex process do not establish live model accuracy.

## Evidence matrix

| Criterion | Implementation and source | Verification and observed evidence | Status |
|---|---|---|---|
| Pattern selection and appropriateness | Supervisor, parallel workers, serial and single baselines in `claimscope/runtime.py`; `choose_mode` routes `--mode auto` (the CLI default; the workspace always runs parallel workers so each agent is visible) to a single pass for two documents up to 400,000 characters and to parallel workers otherwise, matching the better mode in both [long scenario](long-scenario.md) and [six-document scenario](multi-scenario.md); rationale in [architecture](architecture.md) | `test_end_to_end` exercises all three modes; `test_parallel_extractions_overlap_and_sequential_does_not` checks overlap | Implemented |
| Coordination topology | Coordinator schedules isolated tasks and persists outputs in `runtime.py` and `persistence.py` | `test_parallel_extractions_overlap_and_sequential_does_not` and `test_process_crash_recovers_committed_task` | Implemented |
| Separation of concerns | Coordinator, extraction, comparison and independent verification in `runtime.py`, `provider.py` and `verification.py` | `test_end_to_end` checks verified findings and review gate | Implemented |
| Context isolation mechanics | Fresh ephemeral Codex process and separate working directory per call in `provider.py` | `test_isolated_calls_treat_document_as_data` checks distinct directories and separated source payloads using a simulated CLI | Implemented, simulated boundary test |
| Durable external state | SQLite task, metadata and decision checkpoints in `persistence.py` | `test_process_crash_recovers_committed_task` verifies recovery after process termination | Implemented |
| Explicit delegation contracts | Objectives, output schemas, allowed sources and task restrictions in `provider.py`; [architecture](architecture.md) | `test_isolated_calls_treat_document_as_data` checks schema and invocation boundaries | Implemented |
| Instructive errors and schema enforcement | JSON schemas and provider error handling in `provider.py`; semantic and provenance checks in `runtime.py` and `verification.py` | `test_malformed_assessment_fails_without_retry` and `test_invalid_evidence_is_quarantined` check invalid outputs | Implemented |
| Idempotency and safe retries | Stable task IDs, selective retry and call limits in `runtime.py` and `persistence.py` | `test_failure_retry_and_resume`, `test_malformed_assessment_fails_without_retry`, `test_call_budget_and_input_mismatch` | Implemented |
| Durable checkpointing | Committed task results, workspace locking and input fingerprints in `persistence.py` and `runtime.py` | `test_process_crash_recovers_committed_task` verifies completed tasks are reused | Implemented |
| Deterministic verification loops | Provenance and normalization checks in `verification.py`; automated test and lint commands in [runbook](runbook.md) | `test_matching_and_provenance`, `test_number_and_date_equivalence`, `test_inconsistent_numeric_claims_cannot_be_marked_consistent`; suite and Ruff passed | Implemented |
| Hard hooks versus soft guidelines | Codex hooks registered in `.codex/hooks.json`, implemented in `scripts/hooks/`, execute gates with exit 2 on denial | `tests/test_dev_hooks.py` covers Codex event shapes; live probe evidence is in [hooks evidence](hooks-evidence.md) | Implemented |
| Human-in-the-loop controls | Review decisions and gated report in `runtime.py`, `ui.py` and `cli.py` | `test_end_to_end` checks gate; Streamlit AppTest exercises review, approval and download availability | Implemented |
| Critical path and latency optimization | Dependency-DAG timing and slack in `metrics.py`; elapsed time is measured separately | `test_critical_path` checks a 5-second path and 2-second branch slack | Implemented |
| Headless runbook specifications | CLI limits in `cli.py` and `runtime.py`; [runbook](runbook.md) | Clean-environment CLI smoke analyzed, blocked premature export, approved four findings and exported | Implemented |
| Token budget and cost efficiency | Observed input/output usage and separate conservative estimates in `runtime.py`, `persistence.py` and `metrics.py` | `test_token_reservations_and_recovery` checks budget admission and crash reservation | Measured on archived inputs. See [assessment data and tokens per correct result](release.md). No billing estimate. |

See the [saved plan and per-task slack](../work/google-plan.md) for the historical Google recording.

## Verification record

The revised release passed all 140 tests with the pinned MiniLM encoder, including previously skipped semantic checks. Ruff, mypy with untyped bodies enabled and a wheel build passed. The verification log and separate benchmark evidence are in [the release report](release.md).

The Google recording, [live source-span smoke](span-smoke.md), benchmark JSON files under benchmarks/results and live development hook probe are historical evidence. The current release used local tests, a Streamlit AppTest, synthetic mock runs and offline replay. The model service has not been retested. Matching recall, model error and the cost of redundant verification remain limitations. The runtime hook guards worker startup. Individual unexpected tool events inside a worker are detected after the invocation returns.
