# CrosscheckAI operations

## Prepare the environment

Use Python 3.11 or newer and uv from the extracted project root. Both PowerShell and POSIX shells accept these commands.

```text
uv sync --locked --all-groups
uv run --locked --all-groups python scripts/verify_release.py
```

The verification command checks out the pinned MiniLM assets only if absent. Set CLAIMSCOPE_EMBEDDINGS to auto or leave it unset. Verification stops if the files are missing, if their hashes differ or if the encoder cannot load. Ordinary matching can fall back to lexical rules without the model. For a model-backed run, check Codex login and model availability before supplying authorized documents. Store work directories on a local disk with restricted access. They contain text and decisions. Use a short Windows path such as C:\CrosscheckAI.

## Unattended analysis

For a reproducible offline example run the following command with a fresh workspace. To process authorized inputs with Codex, replace mock with codex and supply distinct filenames. Never switch providers automatically.

```text
uv run --locked claimscope analyze datasets/smoke/campus-1.txt datasets/smoke/campus-2.txt --provider mock --mode parallel --work work/campus --max-workers 4 --max-attempts 2 --task-timeout 120 --max-tasks 128 --max-calls 256 --token-budget 2000000
uv run --locked claimscope status work/campus
```

Capture stdout JSON, stderr and exit status. Analysis returns zero for review or completion with full coverage. Incomplete coverage, budget exhaustion and failed runs return nonzero. Invalid arguments may fail before a workspace exists. Inspect state, diagnostics, tasks and coverage before resuming. The command line defaults to auto. For two documents with at most 400,000 extracted characters total, auto selects single mode. Larger sets use parallel mode. Both sequential and parallel use the worker graph.

| Bound | CLI default | Web app |
|---|---:|---:|
| Concurrent workers per parallel run | 4 | 8 |
| Turns per worker call | 1 | 1 |
| Recursive delegation depth | 0 | 0 |
| Seconds per external call | 120 | 120 |
| Attempts per task in one execution | 2 | 2 |
| Tasks per workspace | 128 | 128 |
| External calls including retries and resumes | 256 | 256 |
| Estimated token admission budget | 2,000,000 | 8,000,000 |

The default maximum is 256 external turns across attempts, with one completed turn per accepted call. The worker command disables shell and subagents. The coordinator alone schedules tasks. A typical multi-agent path has three stages. Extraction precedes matching, then comparison and verification run side by side. One optional source repair adds a fourth stage. The Python-only align_topics option can add a stage before matching, for at most five with repair. A repair has one attempt per source. A single-agent analysis has one stage. Local evidence validation, human decisions and export are outside the timed agent graph.

Token reservations account for concurrent calls and interrupted work. The admission budget is an estimate. Check observed, estimated and reserved tokens separately. The longest dependency path excludes queueing. Slack measures delay available before that path grows. Summed task time divided by elapsed time estimates speedup. A measured speedup requires separate runs.

## Failure policy

| Condition | Automatic action | Operator response |
|---|---|---|
| Timeout, connection reset, HTTP 429 or 502–504 | Retry within the attempt and call limits with exponential delay | Wait for recovery and resume the same workspace. Inspect rate limits first. |
| Authentication or missing model | Stop the failed task without automatic retry | Check login and configured model access. Resume after correction. |
| Invalid schema, duplicate ID or malformed assessment | Stop without repeating the invalid batch | Inspect diagnostic details and the contract. Fix the cause before resuming. |
| Invalid quotation or unknown span | Discard affected evidence and record a warning | Extraction can request one targeted repair. Unresolved warnings block approval and export. Start fresh after correcting input. |
| Optional topic alignment fails | Use original labels and retain task diagnostics | Check coverage and review possible missed matches. |
| Token, task or call limit reached | Stop further affected work and preserve checkpoints | Inspect usage. Change limits explicitly or split inputs in a fresh workspace. |
| Interrupted process | Retain completed tasks and account for outstanding reservations on recovery | Repeat the original analyze command. Confirm no other writer holds the lock. |
| Changed source, model, provider, mode or alignment | Reject incompatible reuse | Choose a new workspace. |
| Scan without text or duplicate filename | Stop before analysis | Apply OCR or rename files. |
| Pending decision, missing coverage or hook error | Deny export | Inspect warnings and review every finding. Never edit the database to force completion. |

A manual resume is a new execution. Completed tasks are reused. A previously interrupted external call may have consumed tokens, so its reservation is retained as an estimate. The supervisor never loops unattended after a terminal failure.

## Review and export

Inspect both quoted sources for each ID. A verified finding can be approved, rejected or flagged with review. An unverified finding can only be rejected. Decisions require review or complete state. Approval also requires full coverage. Repeat the decision command for each real ID using the appropriate choice.

```text
uv run --locked claimscope decide work/campus FINDING_ID approved
uv run --locked claimscope report work/campus --output campus.json
```

For a self-contained example with four simulated approvals in a disposable mock workspace, run `uv run --locked python scripts/demo_report.py`. The script checks the lock before each decision. It accepts no external input and never approves a live run.

## Streamlit demonstration

Set the provider before launch. In PowerShell use `$env:CROSSCHECKAI_PROVIDER = "mock"` followed by `uv run --locked claimscope ui`. In Bash use `CROSSCHECKAI_PROVIDER=mock uv run --locked claimscope ui`. The default is Codex. Verify the provider label before uploading. Open the two TXT files in datasets/smoke, start analysis, flag a finding, compare both quotes and review all four. Download JSON and reopen the saved run to verify persistence. The archive includes a separate recorded Google example where review is still pending.

## Platform checks

The lock uses msvcrt byte-range locking on Windows and fcntl on POSIX. Closing the file releases the lock. The portable verification command tests actual POSIX contention on Linux and simulates the Windows branch. Native Windows and a live Codex run remain separate validation steps. The development hooks in .codex/hooks.json assume a Git checkout, a POSIX shell, python3 and trusted hooks. Use WSL or Git Bash for those development hooks. The Python application gates work independently of Git.
