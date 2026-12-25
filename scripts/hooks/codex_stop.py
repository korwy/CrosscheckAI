"""Run repository quality gates when the Codex agent is about to stop."""

import json
import subprocess
import sys
from pathlib import Path

COMMANDS = [
    "uv run --all-groups ruff check claimscope tests benchmarks scripts/smoke_ui.py",
    "uv run --all-groups pytest -q -x",
]


def main() -> int:
    try:
        event = json.load(sys.stdin)
        if isinstance(event, dict) and event.get("stop_hook_active") is True:
            return 0
    except (ValueError, TypeError):
        pass
    root = Path(__file__).resolve().parents[2]
    for command in COMMANDS:
        try:
            result = subprocess.run(
                command,
                cwd=root,
                shell=True,
                check=False,
                capture_output=True,
                text=True,
                timeout=300,
            )
            output = result.stdout + result.stderr
            if result.returncode:
                return block(command, output)
        except subprocess.TimeoutExpired as error:
            output = (error.stdout or b"") + (error.stderr or b"")
            if isinstance(output, bytes):
                output = output.decode(errors="replace")
            return block(command, output)
    return 0


def block(command: str, output: str) -> int:
    reason = (
        f"Quality gate failed: {command}. Fix the failures shown below before finishing.\n"
        + "\n".join(output.splitlines()[-30:])
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
