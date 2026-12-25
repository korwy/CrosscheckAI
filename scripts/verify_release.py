"""Run from the repository root using uv run --locked --all-groups python scripts/verify_release.py."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def run(*args: str):
    print("Running", " ".join(args), flush=True)
    subprocess.run(args, cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1"), check=True)


if __name__ == "__main__":
    run(sys.executable, "scripts/prepare_model.py")
    run(sys.executable, "-m", "pytest", "-q", "-rs")
    run(
        "ruff",
        "check",
        "claimscope",
        "tests",
        "benchmarks",
        "scripts",
    )
    run("mypy", "--check-untyped-defs", "claimscope")
    with TemporaryDirectory() as output:
        run("uv", "build", "--wheel", "--out-dir", output)
