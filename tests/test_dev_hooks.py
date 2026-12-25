"""Regression coverage for the Codex development hooks."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRE = ROOT / "scripts/hooks/codex_pre_tool_use.py"
STOP = ROOT / "scripts/hooks/codex_stop.py"


def run(script: Path, event: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(script)], check=False, input=json.dumps(event), text=True, capture_output=True, cwd=ROOT)


def pre(tool: str, tool_input: dict) -> subprocess.CompletedProcess[str]:
    return run(PRE, {"cwd": str(ROOT), "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input})


def denied(result: subprocess.CompletedProcess[str]) -> None:
    assert result.returncode == 2
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_apply_patch_absolute_ground_truth_is_denied() -> None:
    denied(pre("apply_patch", {"command": f"*** Begin Patch\n*** Update File: {ROOT}/datasets/smoke/truth.json\n@@\n-x\n+y\n*** End Patch"}))


def test_apply_patch_new_benchmark_result_is_denied() -> None:
    denied(pre("apply_patch", {"command": "*** Begin Patch\n*** Add File: benchmarks/results/new.json\n+{}\n*** End Patch"}))


def test_apply_patch_source_file_is_allowed() -> None:
    assert pre("apply_patch", {"command": "*** Begin Patch\n*** Update File: claimscope/ui.py\n@@\n-x\n+y\n*** End Patch"}).returncode == 0


def test_ls_benchmarks_is_allowed() -> None:
    assert pre("Bash", {"command": "ls benchmarks"}).returncode == 0


def test_rm_rf_is_denied() -> None:
    denied(pre("Bash", {"command": "rm -rf build"}))


def test_force_push_is_denied() -> None:
    denied(pre("Bash", {"command": "git push --force origin x"}))


def test_auth_read_is_denied() -> None:
    denied(pre("Bash", {"command": "cat ~/.codex/auth.json"}))


def test_redirect_to_ground_truth_is_denied() -> None:
    denied(pre("Bash", {"command": "echo x > datasets/smoke/truth.json"}))


def test_invalid_json_is_denied() -> None:
    result = subprocess.run([sys.executable, str(PRE)], check=False, input="{", text=True, capture_output=True, cwd=ROOT)
    denied(result)


def test_active_stop_hook_is_allowed_without_running_gate() -> None:
    result = run(STOP, {"stop_hook_active": True})
    assert result.returncode == 0
    assert not result.stdout
