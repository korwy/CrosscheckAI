"""Codex PreToolUse guard for benchmark inputs and dangerous shell commands."""

import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTECTED_PATTERNS = (
    re.compile(r"^datasets/.+/truth\.json$"),
    re.compile(r"^datasets/.+/pairs\.json$"),
    re.compile(r"^datasets/.+/positions\.json$"),
    re.compile(r"^benchmarks/results/.+"),
    re.compile(r"^benchmarks/semantic_blind/cases\.tsv$"),
)


def block(message: str) -> int:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": message,
                }
            }
        )
    )
    print(message, file=sys.stderr)
    return 2


def protected(path: str, cwd: Path) -> str | None:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = cwd / candidate
    try:
        relative = candidate.resolve().relative_to(ROOT).as_posix()
    except (OSError, ValueError):
        return None
    return relative if any(pattern.fullmatch(relative) for pattern in PROTECTED_PATTERNS) else None


def patch_paths(patch: str):
    for line in patch.splitlines():
        match = re.match(r"\*\*\* (?:Update|Add|Delete) File: (.+)$", line)
        if match:
            yield match.group(1).strip()
        match = re.match(r"\*\*\* Move to: (.+)$", line)
        if match:
            yield match.group(1).strip()


def main() -> int:
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise TypeError
    except (ValueError, TypeError):
        return block("Hook received invalid input.")
    tool = event.get("tool_name")
    data = event.get("tool_input")
    cwd = Path(str(event.get("cwd") or ROOT)).expanduser()
    if not isinstance(data, dict):
        data = {}
    if tool == "apply_patch":
        for path in patch_paths(str(data.get("command", ""))):
            relative = protected(path, cwd)
            if relative:
                return block(
                    f"Blocked: {relative} is evaluation ground truth or a recorded result. Changing it would invalidate the benchmark. Add a new dataset or result file instead."
                )
        return 0
    if tool != "Bash":
        return 0
    command = str(data.get("command", ""))
    patterns = [
        (
            r"\brm\s+(?:-[^\s]*r[^\s]*f[^\s]*|-[^\s]*f[^\s]*r[^\s]*|-r\s+-f|-f\s+-r)\b",
            "rm -rf",
            "remove only explicitly named files after reviewing them",
        ),
        (
            r"\bgit\s+push\b[^\n]*?(?:--force(?:-with-lease)?|(?<!\S)-f(?:\s|$))",
            "git push --force",
            "push normally after reviewing the branch",
        ),
        (
            r"\bgit\s+reset\s+--hard\b",
            "git reset --hard",
            "use git restore on explicitly named files",
        ),
        (
            r"\bgit\s+clean\s+-[^\s]*f",
            "git clean -f",
            "inspect untracked files and remove only named files",
        ),
        (r"\bgit\s+checkout\s+--\s+\.", "git checkout -- .", "restore explicitly named files"),
        (r"--no-verify\b", "--no-verify", "run the configured checks and use the normal command"),
    ]
    for regex, name, advice in patterns:
        if re.search(regex, command):
            return block(f"Blocked: {name} is unsafe here; {advice} instead.")
    if re.search(
        r"\b(?:cat|less|head|tail|curl|cp)\b[^\n]*(?:auth\.json|(?:^|[\s/])\.env(?:\.[\w.-]+)?)",
        command,
        re.IGNORECASE,
    ):
        return block(
            "Blocked: accessing auth.json or .env secrets is unsafe; use the application's secret configuration without printing, copying, or transmitting credentials."
        )
    # Shell redirections and file-mutating utilities are checked against protected paths.
    tokens = shlex.split(command, posix=True)
    for index, token in enumerate(tokens):
        target = (
            tokens[index + 1]
            if token in {">", ">>"} and index + 1 < len(tokens)
            else (token.lstrip("><") if token.startswith((">", ">>")) else None)
        )
        if target:
            relative = protected(target, cwd)
            if relative:
                return block(
                    f"Blocked: shell write to protected path {relative}; use a new dataset or result file instead."
                )
        if token in {"tee", "mv", "cp", "rm"} or (
            token == "sed" and index + 1 < len(tokens) and "-i" in tokens[index + 1]
        ):
            for candidate in tokens[index + 1 :]:
                relative = protected(candidate, cwd)
                if relative:
                    return block(
                        f"Blocked: shell write to protected path {relative}; use a new dataset or result file instead."
                    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
