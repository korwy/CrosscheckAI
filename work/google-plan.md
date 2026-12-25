# Google reports · saved task plan and review state

The archived Google 2023 and 2024 comparison completed all 15 tasks. Review remains open. The saved database contains three approvals and 162 pending decisions across 165 candidates. Export stays locked. The campus example uses a separate workspace.

The coordinator assigned four document readers. The matcher consumed 445 claims and produced five batches. A comparison worker and a separate verification worker assessed each batch independently. Human review follows the deterministic evidence checks.

## Dependency schedule

| Task | Prerequisites | Status | Attempts | Seconds | Slack (s) | Tokens |
|---|---|---|---:|---:|---:|---:|
| extract-1f617011f472ccb887b0 | None | done | 1 | 62.734 | 43.120 | 24,374 |
| extract-ebcb978d149c95af14dc | None | done | 1 | 40.695 | 65.159 | 18,857 |
| extract-2589e748170dd30ff7d4 | None | done | 1 | 72.189 | 33.664 | 21,347 |
| extract-aeab8b0989e6d80a0c35 | None | done | 1 | 105.853 | 0.000 | 22,583 |
| match | extract-1f617011f472ccb887b0, extract-ebcb978d149c95af14dc, extract-2589e748170dd30ff7d4, extract-aeab8b0989e6d80a0c35 | done | 1 | 0.163 | 0.000 | 0 |
| compare-e391bb4ae24954a18e02 | match | done | 1 | 73.105 | 7.789 | 29,203 |
| verify-e391bb4ae24954a18e02 | match | done | 1 | 80.894 | 0.000 | 29,668 |
| compare-c059535bbec659096138 | match | done | 1 | 71.493 | 9.402 | 28,991 |
| verify-c059535bbec659096138 | match | done | 1 | 77.495 | 3.399 | 29,394 |
| compare-f6694555886df80ed1ab | match | done | 1 | 71.792 | 9.103 | 28,960 |
| verify-f6694555886df80ed1ab | match | done | 1 | 73.511 | 7.384 | 29,110 |
| compare-3ba3d9745fce3de6ce96 | match | done | 1 | 77.835 | 3.060 | 29,410 |
| verify-3ba3d9745fce3de6ce96 | match | done | 1 | 80.804 | 0.090 | 29,509 |
| compare-8e1ba593cd457ecd6ff7 | match | done | 1 | 19.320 | 61.574 | 17,335 |
| verify-8e1ba593cd457ecd6ff7 | match | done | 1 | 19.815 | 61.079 | 17,351 |

## Timing and budget

The critical path runs through extract-aeab8b0989e6d80a0c35 → match → verify-e391bb4ae24954a18e02. It took 186.911 seconds. Elapsed time was 197.864 seconds including queueing and overhead. Task durations sum to 927.698 seconds. Dividing this sum by elapsed time gives an estimated 4.69× ratio. Slide 17 shows a separate measured comparison.

The workers used 308,423 input tokens and 47,669 output tokens, totaling 356,092 against an 8,000,000 token admission budget. The archived configuration allowed 128 tasks and 256 calls.

## Inspect the archived run

The [SQLite database](../evidence/archive/google/claimscope.sqlite3) contains the original task results, source passages and recorded decisions. The two source excerpts are the [2023 core PDF](../datasets/demo/google-emissions/google-emissions-core-2023.pdf) and the [2024 core PDF](../datasets/demo/google-emissions/google-emissions-core-2024.pdf). The [metrics summary](../evidence/google-metrics.json) uses the [timing calculation](../claimscope/metrics.py).

To preserve the recorded state, copy the database to a new directory before opening it in CrosscheckAI. In a read-only SQLite viewer, the following queries show how the task count differs from the number of recorded approvals.

```sql
SELECT kind, status, COUNT(*) AS task_count, SUM(tokens) AS tokens
FROM tasks
GROUP BY kind, status
ORDER BY kind, status;

SELECT decision, COUNT(*) AS recorded_decisions
FROM decisions
GROUP BY decision;
```

The task counts sum to 15 and the token counts sum to 356,092. The decisions table has three approvals. The 162 findings without recorded decisions still require review.
