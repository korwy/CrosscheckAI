"""Local workflow policy hooks."""

import json
import subprocess
import sys
from pathlib import Path


def enforce(name: str, event: dict) -> None:
    """Run a policy hook and fail closed on errors."""
    if name not in ("pre_tool_use", "stop"):
        raise ValueError("Unknown hook")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name(name + ".py"))],
        check=False,
        input=json.dumps(event),
        text=True,
        capture_output=True,
        timeout=10,
    )
    if result.returncode:
        raise PermissionError(result.stderr.strip() or f"{name} hook failed")
