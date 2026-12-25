"""Check the actual provider command and working directory. Exit 2 blocks execution."""

import json
import re
import sys
import tempfile
from pathlib import Path


def closed_schema(node: dict) -> bool:
    if not isinstance(node, dict):
        return False
    if node.get("type") == "string":
        return True
    if node.get("type") == "array":
        return closed_schema(node.get("items", {}))
    properties = node.get("properties")
    required = node.get("required")
    return bool(
        node.get("type") == "object"
        and node.get("additionalProperties") is False
        and isinstance(properties, dict)
        and properties
        and isinstance(required, list)
        and set(required) == set(properties)
        and all(closed_schema(child) for child in properties.values())
    )


def allowed(event: dict) -> bool:
    argv = event["argv"]
    cwd = Path(event["cwd"]).resolve()
    if not cwd.is_dir() or cwd.parent != Path(tempfile.gettempdir()).resolve():
        return False
    if not cwd.name.startswith("claimscope-worker-"):
        return False
    expected = [
        "codex",
        "exec",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--ignore-user-config",
        "--ignore-rules",
        "--no-subagents",
        "-c",
        "features.shell_tool=false",
        "-c",
        'approval_policy="never"',
        "--output-schema",
    ]
    if not isinstance(argv, list) or argv[: len(expected)] != expected:
        return False
    schema = Path(argv[len(expected)])
    if schema.is_symlink() or schema.resolve() != cwd / "schema.json" or not schema.is_file():
        return False
    definition = json.loads(schema.read_text(encoding="utf-8"))
    if not closed_schema(definition) or definition["type"] != "object":
        return False
    tail = argv[len(expected) + 1 :]
    if tail == ["--json", "-"]:
        return True
    return (
        len(tail) == 6
        and tail[:2] == ["--json", "--model"]
        and re.fullmatch(r"[A-Za-z0-9_.-]+", tail[2]) is not None
        and tail[3:] == ["-c", 'model_reasoning_effort="high"', "-"]
    )


def main() -> int:
    try:
        permitted = allowed(json.load(sys.stdin))
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, RecursionError):
        permitted = False
    if not permitted:
        print("Provider invocation denied by policy.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
