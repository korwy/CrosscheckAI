"""Policy, checkpoint and payload regressions. No live provider access."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks.run import efficiency
from claimscope import matching, provider, runtime
from claimscope.errors import InvalidOutput, ProviderError, TransientProviderError, describe
from claimscope.hooks.pre_tool_use import allowed
from claimscope.persistence import RunLock, Store
from claimscope.provider import MockProvider
from claimscope.verification import guard_agreement, normalize_assertion


@pytest.fixture
def inputs(tmp_path):
    paths = []
    for name, number in (("first", 10), ("second", 15)):
        path = tmp_path / (name + ".txt")
        path.write_text(
            f"Capacity: Hall holds {number} people.\n\nFee: Booking costs {number} dollars."
        )
        paths.append(str(path))
    return paths, str(tmp_path / "work")


@pytest.mark.parametrize("mode", ["single", "auto"])
@pytest.mark.parametrize("case", ["invalid", "partial", "span"])
def test_single_warnings_cannot_be_silently_exported(inputs, monkeypatch, mode, case):
    paths, work = inputs

    class Bad(MockProvider):
        def call(self, kind, payload):
            result, usage = super().call(kind, payload)
            if case == "span":
                result["warnings"] = [{"code": "invalid_source_span"}]
                result["findings"].clear()
            else:
                for f in result["findings"][: 1 if case == "partial" else None]:
                    f["left"]["quote"] = "fabricated text"
            return result, usage

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Bad())
    result = runtime.run(paths, work, provider="mock", mode=mode)
    assert not result["coverage"]["complete"] and result["coverage"]["warnings"]
    assert len(result["findings"]) == int(case == "partial")
    for finding in result["findings"]:
        with pytest.raises(ValueError, match="Incomplete coverage"):
            runtime.decide(work, finding["id"], "approved")
        runtime.decide(work, finding["id"], "rejected")
    assert runtime.status(work)["state"] != "complete"
    with pytest.raises(PermissionError):
        runtime.report(work)


def test_empty_clean_result_is_allowed(inputs):
    paths, work = inputs
    Path(paths[1]).write_text("Unrelated: A different topic entirely.")
    result = runtime.run(paths, work, mode="single", provider="mock")
    assert result["coverage"] == {"complete": True, "warnings": []}
    assert runtime.report(work)["findings"] == []


@pytest.mark.parametrize(
    "coverage,expected",
    [
        (None, 2),
        ({}, 2),
        ({"complete": True}, 2),
        ({"complete": False, "warnings": []}, 2),
        ({"complete": True, "warnings": [{"code": "invalid_source_span"}]}, 2),
        ({"complete": 1, "warnings": []}, 2),
        ({"complete": True, "warnings": []}, 0),
    ],
)
def test_hook_checks_coverage_independently(coverage, expected):
    event = {"state": "complete", "findings": [{"decision": "approved", "verified": True}]}
    if coverage is not None:
        event["coverage"] = coverage
    script = Path(runtime.__file__).parent / "hooks" / "stop.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == expected


@pytest.mark.parametrize("state", ["failed", "running", "budget", "unknown"])
def test_no_decisions_outside_review(inputs, state):
    paths, work = inputs
    result = runtime.run(paths, work, provider="mock")
    store = Store(work)
    store.put("state", state)
    for action in ("approved", "rejected", "review"):
        with pytest.raises(ValueError, match="Review is unavailable"):
            runtime.decide(work, result["findings"][0]["id"], action)
    assert not store.decisions()
    with pytest.raises(PermissionError):
        runtime.report(work)


def test_revised_assessment_needs_fresh_approval(inputs):
    paths, work = inputs
    r = runtime.run(paths, work, provider="mock", mode="single")
    for f in r["findings"]:
        runtime.decide(work, f["id"], "approved")
    assert runtime.report(work)["state"] == "complete"
    store = Store(work)
    task = store.tasks()[0]
    task["result"]["findings"][0]["reason"] = "Changed explanation"
    store.finish(task["id"], task["result"], 0, 0)
    assert runtime.status(work)["state"] == "review"
    with pytest.raises(PermissionError):
        runtime.report(work)


def test_exclusive_lock_released_even_after_exception(tmp_path):
    with pytest.raises(ValueError), RunLock(tmp_path):
        with pytest.raises(RuntimeError, match="active run"), RunLock(tmp_path):
            pytest.fail("Concurrent writer allowed")
        raise ValueError("simulated failure")
    with RunLock(tmp_path):
        pass


def test_repair_alignment_stages_and_checkpoint_reuse(inputs, monkeypatch):
    paths, work = inputs

    class Repair(MockProvider):
        def call(self, kind, payload):
            r, u = super().call(kind, payload)
            if kind == "extract" and len(payload["sections"]) == 2:
                r["claims"][0]["quote"] = "invented"
            return r, u

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Repair())
    for _ in range(2):
        result = runtime.run(paths, work, provider="mock", align_topics=True)
        assert result["coverage"]["complete"]
        assert result["metrics"]["dependency_stages"] == 5
        assert all(t["attempts"] == 1 for t in result["tasks"])


def test_optional_alignment_cannot_overrun_task_limit(inputs):
    paths, work = inputs
    with pytest.raises(ValueError, match="Task limit"):
        runtime.run(paths, work, provider="mock", max_tasks=3, align_topics=True)
    assert len(Store(work).tasks()) <= 3


@pytest.mark.parametrize(
    "message,retry",
    [
        ("HTTP 429", True),
        ("HTTP 502", True),
        ("HTTP 503", True),
        ("HTTP 504", True),
        ("Connection reset", True),
        ("authentication failed 401", False),
        ("model not found", False),
        ("schema rejected", False),
    ],
)
def test_provider_retry_classification(monkeypatch, message, retry):
    monkeypatch.setattr(provider, "enforce", lambda *a: None)
    monkeypatch.setattr(
        provider.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=1, stderr=message + " NEVER_LOG_SECRET"),
    )
    with pytest.raises(ProviderError) as ex:
        provider.CodexProvider().call("compare", {})
    assert isinstance(ex.value, TransientProviderError) is retry
    assert "NEVER_LOG_SECRET" not in str(ex.value)


def test_error_counts_and_redaction():
    with pytest.raises(InvalidOutput, match="Expected 1 assessments, received 0"):
        runtime.validate_assessments({"assessments": []}, [{"id": "a"}])
    assert "uv sync" in describe(ModuleNotFoundError("secret"), "match")
    assert "secret" not in describe(Exception("secret"), "match")


def test_bad_provider_cannot_make_multiple_turns(monkeypatch):
    events = [
        {"type": "item.completed", "item": {"type": "agent_message", "text": "{}"}},
        {"type": "turn.completed"},
        {"type": "turn.completed"},
    ]
    monkeypatch.setattr(provider, "enforce", lambda *a: None)
    monkeypatch.setattr(
        provider.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, events))),
    )
    with pytest.raises(ProviderError, match="one completed turn"):
        provider.CodexProvider().call("compare", {})


def test_pre_hook_checks_schema_contents():
    with tempfile.TemporaryDirectory(prefix="claimscope-worker-") as directory:
        path = Path(directory) / "schema.json"
        event = {
            "cwd": directory,
            "argv": [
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
                str(path),
                "--json",
                "-",
            ],
        }
        for schema in (
            provider.EXTRACT_SCHEMA,
            provider.ASSESS_SCHEMA,
            provider.SINGLE_SCHEMA,
            provider.ALIGN_SCHEMA,
            provider.EXTRACT_MANY_SCHEMA,
        ):
            path.write_text(json.dumps(schema))
            assert allowed(event)
        path.write_text('{"type":"object","additionalProperties":true}')
        assert not allowed(event)


def test_excerpts_keep_quotes_context_and_order():
    text = (
        "Title\n"
        + "z " * 1200
        + "limit is 10. Rule applies to staff. "
        + "y " * 1400
        + "limit is 10."
    )
    excerpt = runtime._evidence_window(text, {"limit is 10.", "Rule applies to staff."})
    assert excerpt.startswith("Title") and len(excerpt) < len(text)
    assert excerpt.count("limit is 10.") == 2 and excerpt.count("Rule applies") == 1
    assert runtime._evidence_window(text, {"missing"}) == text


def test_different_objects_but_shared_process():
    a = {
        "topic": "vehicle log review location",
        "quote": "The office reviews the vehicle log daily.",
    }
    b = {"topic": "safety log review location", "quote": "They review the safety log each week."}
    assert matching.different_subjects(a, b)
    assert not matching.different_subjects(a, dict(b, quote="Review the safety log every 30 days."))
    assert not matching.different_subjects(a, dict(a, quote="Vehicle log review occurs weekly."))


def test_guard_retains_agent_rationale():
    f = {
        "left": {"quote": "The sound level is unclear."},
        "right": {"quote": "It may be loud."},
        "reason": "Both discuss sound.",
        "label": "CONSISTENT",
    }
    checked = guard_agreement(f)
    assert checked["label"] == "AMBIGUOUS" and checked["original_reason"] == f["reason"]
    assert guard_agreement(dict(f, label="CONTRADICTION"))["label"] == "CONTRADICTION"
    assert guard_agreement(dict(f, left=f["right"]))["label"] == "CONSISTENT"


@pytest.mark.parametrize(
    "a,b",
    [
        ("Entry at 12 am.", "Entry at 00:00."),
        ("Entry at 12 pm.", "Entry at 12:00."),
        ("Entry at 9:30 pm.", "Entry at 21:30."),
        ("It costs $23.", "It costs 23 dollars."),
        ("The bus holds 52 people.", "The bus has room for 52 people."),
    ],
)
def test_equivalent_forms(a, b):
    assert normalize_assertion(a) == normalize_assertion(b)
    assert normalize_assertion(a) != normalize_assertion("Staff only. " + b)


def test_cost_requires_real_observations_and_correct_predictions():
    case = {"scores": {"correct": 4}, "runs": [{"metrics": {"observed_tokens": 20}}]}
    assert efficiency(case)["observed_tokens_per_correct"] == 5
    case["scores"]["correct"] = 0
    assert efficiency(case)["observed_tokens_per_correct"] is None


def test_explicit_subject_separation():
    a = {"topic": "harbor opening time", "quote": "Harbor opening time: The harbor opens at 09:00."}
    b = {
        "topic": "station opening time",
        "quote": "Station opening time: The station opens at 09:00.",
    }
    assert matching.different_subjects(a, b)
    assert not matching.different_subjects(a, dict(a, quote=a["quote"].replace("09:00", "08:00")))


def test_large_index_keeps_lexical_and_property_matches(monkeypatch):
    from claimscope import embeddings

    monkeypatch.setattr(embeddings, "encoder", lambda: None)
    rows = [
        {
            "doc": str(i % 2),
            "ref": str(i),
            "quote": f"Price for lot {i}.",
            "topic": f"lot {i} price",
        }
        for i in range(80)
    ]
    baseline = matching.match(rows)
    monkeypatch.setattr(
        matching,
        "_candidate_indices",
        lambda claims, *args: matching.combinations(range(len(claims)), 2),
    )
    assert baseline == matching.match(rows)


def test_runlock_windows_byte_range(tmp_path, monkeypatch):
    from claimscope import persistence

    calls = []
    fake = SimpleNamespace(LK_NBLCK=2, locking=lambda fd, kind, n: calls.append((kind, n)))
    lock = RunLock(tmp_path)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(persistence, "sys", SimpleNamespace(platform="win32"))
    with lock:
        assert lock.file.tell() == 0
    assert lock.file.closed and calls == [(2, 1)]
