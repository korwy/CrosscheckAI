# Governance and recovery

## Enforcement boundaries

### Layer 1: development hooks on the Codex coding agent

The development hooks are Codex hooks registered in `.codex/hooks.json`, with scripts in `scripts/hooks/`. `PreToolUse` is triggered on every Bash and `apply_patch` call of the Codex coding agent; it blocks edits to evaluation ground truth and recorded results, along with dangerous shell commands, before the tool runs. `Stop` runs Ruff and pytest and keeps the agent from finishing until both pass. Codex requires hooks to be trusted once; review and trust them in the Codex app or the TUI hooks view. The live probe and observed block messages are recorded in [hooks evidence](hooks-evidence.md).

### Layer 2: runtime gates inside CrosscheckAI

`claimscope/hooks/pre_tool_use.py` checks every Codex worker launch: the exact command, read-only sandbox, disabled shell and subagents, and isolated working folder. It blocks with exit code 2 before the worker starts. `claimscope/hooks/stop.py` blocks report export with exit code 2 unless every finding is verified and approved, or rejected. This runtime gate checks the worker launch, not each tool call inside the worker. Shell and subagents are disabled inside the worker, and the event stream is checked afterwards. Source references and quotations are checked against extracted sections by `claimscope/verification.py`.

Prompts, AGENTS.md-style instructions and docs are soft guidance. These scripts are hard gates at the boundaries they check.

## Review

Approve or reject each verified finding after inspecting both quotations. Request review to flag a finding while leaving it pending. A flagged finding still needs a final decision. Unverified results can be rejected and are excluded from the report. They cannot be approved or published. Decisions are stored in the run database.

## Checkpoints

Each run uses a SQLite database in the work directory. Tasks have stable IDs and store dependencies, attempts, results, duration and token usage. Recovery retains completed results and makes interrupted work eligible for another attempt. A workspace lock prevents concurrent coordinators from recovering each other's work. An interrupted call may have consumed tokens, so its reservation is charged conservatively.

Keep original input files available for resumption. Changed inputs cannot safely reuse a completed run. Protect the work directory as it includes document text and findings.

## Verification commands

```bash
uv run pytest
uv run ruff check claimscope tests
```

Tests exercise the export gate, policy denial, provenance checks, failure recovery and execution metrics. Consult the engineering evidence for actual results and any remaining limitations.


## Release controls

The application checks review state in both the UI and backend. Only review or completed runs accept decisions. Coverage warnings from single-agent and extraction tasks prevent approval. During export, the workspace lock protects the snapshot and Stop independently checks the complete state, complete coverage, empty warning list and all decisions. Missing coverage data fails closed. A successful comparison with zero relevant pairs may produce an empty report. Rejected or discarded evidence cannot silently turn a coverage failure into a clean comparison.

If both workers mark tentative and explicitly uncertain evidence as consistent, a local check routes the finding to AMBIGUOUS and preserves the original reason. This rule can misread legal permissions or unusual language. A reviewer should inspect the source text. Worker responses must contain exactly one completed turn and one structured final message. The CLI may already have consumed resources before a response fails this check.
