"""Compute dependency critical paths and slack from measured task durations."""

from __future__ import annotations


def summarize(tasks: list[dict], elapsed: float = 0) -> dict:
    by_id = {t["id"]: t for t in tasks}
    finish: dict[str, float] = {}
    paths: dict[str, list[str]] = {}
    visiting = set()
    depth: dict[str, int] = {}

    def visit(id):
        if id in finish:
            return finish[id]
        if id in visiting:
            raise ValueError("Task dependency cycle")
        visiting.add(id)
        task = by_id[id]
        deps = task["deps"]
        predecessor = max(deps, key=visit) if deps else None
        start = visit(predecessor) if predecessor else 0
        depth[id] = 1 + max((depth[d] for d in deps), default=0)
        finish[id] = start + task["seconds"]
        paths[id] = (paths[predecessor] if predecessor else []) + [id]
        visiting.remove(id)
        return finish[id]

    for id in by_id:
        visit(id)
    end = max(finish, key=lambda id: finish[id]) if finish else None
    length = finish[end] if end else 0
    successors: dict[str, list[str]] = {id: [] for id in by_id}
    for t in tasks:
        for dep in t["deps"]:
            successors[dep].append(t["id"])
    latest_start = {}

    def latest(id):
        if id not in latest_start:
            latest_finish = min((latest(s) for s in successors[id]), default=length)
            latest_start[id] = latest_finish - by_id[id]["seconds"]
        return latest_start[id]

    slack = {id: max(0, latest(id) - (finish[id] - by_id[id]["seconds"])) for id in by_id}
    return {
        "dependency_stages": max(depth.values(), default=0),
        "estimated_serial_ratio": round(sum(t["seconds"] for t in tasks) / elapsed, 3)
        if elapsed > 0
        else None,
        "tokens": sum(t["tokens"] for t in tasks),
        "estimated_tokens": sum(t.get("estimated_tokens", 0) for t in tasks),
        "observed_tokens": sum(t["tokens"] - t.get("estimated_tokens", 0) for t in tasks),
        "input_tokens": sum(t.get("input_tokens", 0) for t in tasks),
        "output_tokens": sum(t.get("output_tokens", 0) for t in tasks),
        "reserved_tokens": sum(t["reserved"] for t in tasks),
        "elapsed_seconds": round(elapsed, 3),
        "task_seconds": round(sum(t["seconds"] for t in tasks), 3),
        "critical_path_seconds": round(length, 3),
        "critical_path": paths[end] if end else [],
        "slack": {k: round(v, 3) for k, v in slack.items()},
        "counts": {
            s: sum(t["status"] == s for t in tasks)
            for s in ("pending", "running", "done", "failed", "blocked")
        },
    }
