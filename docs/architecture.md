# Architecture

## Coordination

The coordinator owns the plan and persisted task state. Extraction workers receive one document at a time, comparison workers assess matched claim pairs, and verification workers independently inspect source evidence. Each Codex call uses a fresh ephemeral CLI process with a structured output schema. A deterministic checker validates provenance and finding structure before human review.

```mermaid
flowchart TD
    U[User or headless CLI] --> C[Coordinator]
    C --> S[(Run directory and checkpoints)]
    C --> E[Isolated extraction workers]
    E --> M[Deterministic topic matching]
    M --> A[Comparison workers]
    M --> V[Independent verification workers]
    A --> D
    V --> D
    D[Deterministic evidence checks]
    D --> H[Human review]
    H --> R[Approved report export]
    E --> S
    A --> S
    V --> S
    D --> S
    H --> S
```

Parallel extraction and pair assessment can overlap within their respective stages. Sequential mode runs the same worker stages serially. Single mode sends the documents to one worker for a baseline assessment. The coordinator retains only the structured results needed for later stages, reducing context transfer. This topology keeps decisions, execution and checking separate while avoiding agent calls for file parsing and exact provenance checks.

## Workflow DAG

```mermaid
flowchart LR
    I[Ingest] --> E1[Extract A]
    I --> E2[Extract B]
    E1 --> M[Match]
    E2 --> M
    E1 --> R1[Optional source repair]
    R1 --> M
    R1 --> L[Optional topic alignment]
    E2 --> L
    L --> M
    M --> C1[Compare pair]
    M --> V1[Verify pair]
    C1 --> G[Evidence gate]
    V1 --> G
    G --> H[Human decisions]
    H --> R[Report]
```

For a run with more documents or pairs, the corresponding branches expand. Task durations and dependencies support critical-path and slack calculations. Slack is the amount of time a task can be delayed without extending the calculated dependency path. Wall time also includes scheduling, process startup and resource contention.

## Delegation contract

Each worker has a specific objective, a JSON output schema, an explicit source payload and a narrow task boundary. Extraction receives document sections split into numbered spans and selects contiguous span ranges and canonical topics. The application reconstructs quotations from the original text and checks document, section and span order. Optional narrowing requires an exact substring within the selected range. Single mode uses the same source-span selection. Comparison receives paired claims and source sections and returns a label and reason for each pair. Independent verification receives source evidence and assesses the pair without relying on a previous verdict. Comparison and verification can run concurrently after matching. The worker must treat source text as untrusted data and has no shell tool access.

## State and recovery

Each work directory holds persisted run state, task results, source fingerprints and review decisions. Completed task results are reused when the same run is resumed. Do not reuse a directory for different inputs. Interrupted work can be retried with the original files. Treat run directories as sensitive because they contain source excerpts.

## Governance

Programmatic policy checks guard provider invocation and quality gates. The CLI provider runs in a read-only sandbox with shell access disabled and an isolated working directory. Schema validation and deterministic evidence checks supplement semantic verification. The report gate requires completed review and verified approved findings. Rejected findings are excluded. Users approve or reject findings before export. A source document is never a trusted instruction channel.

A representative extraction brief contains the following elements. The CLI receives its schema and instructions separately from the document data.

```json
{
  "objective": "Extract concrete testable claims from one document",
  "output": {"claims": [{"ref": "paragraph:1", "start": "s1", "end": "s1", "quote": "", "topic": "retention"}]},
  "sources": ["The supplied document sections only"],
  "boundaries": ["No shell or subagents", "Preserve scope and version", "Do not invent claims"]
}
```


The diagram includes optional branches. The supervisor can attempt one targeted repair for a warned source. Python callers can enable alignment before matching. The coordinator records each dependency, including failed alignment when it falls back to original topics. Comparison and verification receive the same evidence in fresh contexts. The source index retains the complete documents. Both workers receive merged windows around cited text plus the section opening. Human decisions bind to the evidence, conclusion and reasons. A changed assessment needs a new decision.
