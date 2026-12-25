# Source-span live smoke

On 18 December 2026, the local Codex CLI used the signed-in ChatGPT account,
GPT 6 Luna and high reasoning effort. Each mode analyzed the two text files in
`datasets/smoke/` once in a fresh work directory. Parallel mode used two workers.
The run used a 2,000,000-token admission budget.

| Mode | Findings | Provenance verified | Errors | Observed tokens | Elapsed seconds | Dependency path seconds |
|---|---:|---:|---:|---:|---:|---:|
| Single | 4 | 4 | 0 | 12,040 | 10.572 | 10.559 |
| Sequential | 4 | 4 | 0 | 47,012 | 29.088 | 15.416 |
| Parallel | 4 | 4 | 0 | 47,017 | 15.477 | 15.444 |

All runs reached human review. These counts establish successful structured
execution and provenance checks for this small example. They do not establish
semantic accuracy. A preceding smoke run before explicit heading guidance
returned only two sequential findings. Model extraction and matching can vary.
The dependency path excludes worker scheduling constraints, so it can be shorter
than sequential wall time. Live timing and token usage vary across runs.

To reproduce, run the following with the mode changed for each run and a fresh
work directory each time.

```bash
uv run claimscope analyze datasets/smoke/campus-1.txt datasets/smoke/campus-2.txt \
  --provider codex --mode parallel --max-workers 2 --work .claimscope/runs/span-smoke
```
