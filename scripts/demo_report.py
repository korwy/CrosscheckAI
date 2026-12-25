"""Build one reproducible smoke-test report in a temporary workspace. No live inputs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from claimscope import runtime

ROOT = Path(__file__).resolve().parents[1]


def main():
    paths = [str(ROOT / "datasets" / "smoke" / f"campus-{i}.txt") for i in (1, 2)]
    with TemporaryDirectory() as work:
        data = runtime.run(paths, work, mode="parallel", provider="mock")
        if len(data["findings"]) != 4 or not data["coverage"]["complete"]:
            raise RuntimeError("Unexpected campus fixture result.")
        for f in data["findings"]:
            try:
                runtime.report(work)
            except PermissionError:
                pass
            else:
                raise RuntimeError("Early export was permitted.")
            runtime.decide(work, f["id"], "approved")
        report = runtime.report(work)
        if len(report["findings"]) != 4:
            raise RuntimeError("Missing approved findings.")
        report["example"] = {
            "provider": "mock",
            "decisions": "four simulated approvals",
            "blocked_before_each_approval": True,
            "source": "datasets/smoke",
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
