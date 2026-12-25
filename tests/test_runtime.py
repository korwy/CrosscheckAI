"""Supervisor, policy, recovery and budget tests."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from claimscope import runtime
from claimscope.metrics import summarize
from claimscope.persistence import Store
from claimscope.provider import MockProvider, TransientProviderError


@pytest.fixture
def files(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records are kept for 30 days.\n\nAccess: Staff may read records.")
    b.write_text("Retention: Records are kept for 60 days.\n\nAccess: Staff may read records.")
    return [str(a), str(b)]


@pytest.mark.parametrize("mode", ["single", "sequential", "parallel"])
def test_end_to_end(files, tmp_path, mode):
    work = str(tmp_path / "work")
    result = runtime.run(files, work, mode=mode, provider="mock")
    assert result["state"] == "review"
    # Multi-agent modes skip the verbatim-identical Access claim before comparison.
    expected = {"CONTRADICTION", "CONSISTENT"} if mode == "single" else {"CONTRADICTION"}
    assert {f["label"] for f in result["findings"]} == expected
    assert all(f["verified"] for f in result["findings"])
    assert len(result["tasks"]) == (1 if mode == "single" else 5)
    with pytest.raises(PermissionError):
        runtime.report(work)
    id = result["findings"][0]["id"]
    assert runtime.decide(work, id, "review")["findings"][0]["flagged"]
    for f in result["findings"]:
        result = runtime.decide(work, f["id"], "approved")
    assert result["state"] == "complete"
    assert len(runtime.report(work)["findings"]) == len(expected)
    before = runtime.status(work)
    after = runtime.run(files, work, mode=mode, provider="mock")
    assert after["state"] == "complete"
    assert [t["attempts"] for t in before["tasks"]] == [t["attempts"] for t in after["tasks"]]


def test_failure_retry_and_resume(files, tmp_path, monkeypatch):
    class Faulty(MockProvider):
        def call(self, kind, payload):
            if kind == "verify":
                raise TransientProviderError("injected")
            return super().call(kind, payload)

    work = str(tmp_path / "work")
    monkeypatch.setattr(runtime, "make_provider", lambda *args: Faulty())
    result = runtime.run(files, work, provider="mock", max_attempts=2)
    assert result["state"] == "failed"
    assert next(t for t in result["tasks"] if t["kind"] == "verify")["attempts"] == 2
    monkeypatch.setattr(runtime, "make_provider", lambda *args: MockProvider())
    result = runtime.run(files, work, provider="mock")
    assert result["state"] == "review"
    assert next(t for t in result["tasks"] if t["kind"] == "verify")["attempts"] == 3
    assert all(t["attempts"] == 1 for t in result["tasks"] if t["kind"] != "verify")


def test_call_budget_and_input_mismatch(files, tmp_path):
    work = str(tmp_path / "work")
    result = runtime.run(files, work, provider="mock", max_calls=1)
    assert result["state"] == "budget"
    assert any(t["status"] == "blocked" for t in result["tasks"])
    result = runtime.run(files, work, provider="mock", max_calls=20)
    assert result["state"] == "review"
    Path(files[0]).write_text("Retention: Changed.")
    with pytest.raises(ValueError, match="different inputs"):
        runtime.run(files, work, provider="mock")


def test_token_reservations_and_recovery(tmp_path):
    store = Store(str(tmp_path / "work"))
    store.add("a", "extract", [], {})
    store.add("b", "extract", [], {})
    assert store.start("a", 70, 100, 10)
    assert not store.start("b", 40, 100, 10)
    store.recover()
    assert store.tasks()[0]["tokens"] == 70
    assert not store.start("a", 40, 100, 10)
    assert store.start("a", 30, 100, 10)


def test_critical_path():
    def t(id, deps, seconds):
        return {
            "id": id,
            "deps": deps,
            "seconds": seconds,
            "status": "done",
            "tokens": 1,
            "reserved": 0,
        }

    metrics = summarize([t("a", [], 3), t("b", [], 1), t("c", ["a", "b"], 2)])
    assert metrics["critical_path"] == ["a", "c"]
    assert metrics["critical_path_seconds"] == 5
    assert metrics["slack"]["b"] == 2


@pytest.mark.parametrize(
    "hook,event",
    [
        ("pre_tool_use", {"argv": ["codex", "exec"], "cwd": "/"}),
        ("stop", {"state": "review", "findings": []}),
    ],
)
def test_hooks_exit_two(hook, event):
    script = Path(runtime.__file__).parent / "hooks" / f"{hook}.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        check=False,
        input=json.dumps(event),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2


def test_invalid_evidence_is_quarantined(files, tmp_path, monkeypatch):
    class Bad(MockProvider):
        def call(self, kind, payload):
            result, tokens = super().call(kind, payload)
            if kind == "extract":
                result["claims"][0]["quote"] = "invented"
            return result, tokens

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Bad())
    result = runtime.run(files, str(tmp_path / "work"), provider="mock")
    assert result["state"] == "review"
    assert not result["coverage"]["complete"]
    assert result["coverage"]["warnings"]
    assert all("invented" not in str(f) for f in result["findings"])
    assert all(t["attempts"] == 1 for t in result["tasks"])
    with pytest.raises(PermissionError):
        runtime.report(str(tmp_path / "work"))


def test_process_crash_recovers_committed_task(files, tmp_path):
    import sqlite3
    import time

    work = tmp_path / "crash"
    code = """
import sys, time
from claimscope import runtime
from claimscope.provider import MockProvider
class Slow(MockProvider):
    def call(self, kind, payload):
        if kind == 'extract' and payload['id'] == 'b.txt':
            time.sleep(60)
        return super().call(kind, payload)
runtime.make_provider = lambda *args: Slow()
runtime.run(sys.argv[2:], sys.argv[1], mode='sequential', provider='mock')
"""
    process = subprocess.Popen([sys.executable, "-c", code, str(work), *files])
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if (work / "claimscope.sqlite3").exists():
                try:
                    with sqlite3.connect(work / "claimscope.sqlite3") as db:
                        statuses = [
                            row[0]
                            for row in db.execute(
                                "SELECT status FROM tasks WHERE kind='extract' ORDER BY rowid"
                            )
                        ]
                    if statuses == ["done", "running"]:
                        break
                except sqlite3.OperationalError:
                    pass
            if process.poll() is not None:
                pytest.fail("Child exited before interruption")
            time.sleep(0.05)
        else:
            pytest.fail("Child did not reach the interruption point")
    finally:
        process.terminate()
        process.wait(timeout=10)

    result = runtime.run(files, str(work), mode="sequential", provider="mock")
    extracts = [t for t in result["tasks"] if t["kind"] == "extract"]
    assert [t["attempts"] for t in extracts] == [1, 2]
    assert result["state"] == "review"


def test_parallel_extractions_overlap_and_sequential_does_not(files, tmp_path, monkeypatch):
    import threading
    import time

    class Observed(MockProvider):
        def __init__(self, parallel):
            self.lock = threading.Lock()
            self.barrier = threading.Barrier(2) if parallel else None
            self.active = 0
            self.peak = 0

        def call(self, kind, payload):
            if kind != "extract":
                return super().call(kind, payload)
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            try:
                if self.barrier:
                    self.barrier.wait(timeout=5)
                else:
                    time.sleep(0.02)
                return super().call(kind, payload)
            finally:
                with self.lock:
                    self.active -= 1

    for mode in ("parallel", "sequential"):
        provider = Observed(mode == "parallel")
        monkeypatch.setattr(runtime, "make_provider", lambda *args, provider=provider: provider)
        result = runtime.run(files, str(tmp_path / mode), mode=mode, provider="mock")
        assert result["state"] == "review"
        assert provider.peak == (2 if mode == "parallel" else 1)


def test_malformed_assessment_fails_without_retry(files, tmp_path, monkeypatch):
    class Malformed(MockProvider):
        def call(self, kind, payload):
            if kind == "verify":
                return {"assessments": [{"id": "wrong", "label": "CONTRADICTION"}]}, 0
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Malformed())
    result = runtime.run(files, str(tmp_path / "work"), provider="mock", max_attempts=4)
    verify = next(t for t in result["tasks"] if t["kind"] == "verify")
    assert verify["status"] == "failed"
    assert verify["attempts"] == 1
    assert "id, label and reason" in verify["error"]
    assert result["diagnostics"][0]["retryable"] is False


def test_failed_call_reservation_is_separate_from_observed_usage(tmp_path):
    class RetryOnce:
        calls = 0

        def call(self, kind, payload):
            self.calls += 1
            if self.calls == 1:
                raise TransientProviderError("timeout")
            return {"claims": []}, {"input_tokens": 100, "output_tokens": 10}

    store = Store(str(tmp_path / "work"))
    doc = {"id": "a", "sections": [{"ref": "p", "text": "Example"}]}
    store.add("a", "extract", [], doc)
    task = store.tasks()[0]
    runtime._execute(store, task, RetryOnce(), "codex", None, 10, 2, [doc])
    metrics = summarize(store.tasks())
    assert metrics["observed_tokens"] == 110
    assert metrics["estimated_tokens"] == runtime.reserve_tokens("extract", doc, "codex")
    assert metrics["tokens"] == metrics["observed_tokens"] + metrics["estimated_tokens"]
    assert metrics["input_tokens"] == 100
    assert metrics["output_tokens"] == 10


def test_unchanged_claims_are_not_compared():
    claims = [
        {"doc": "a", "ref": "p:1", "quote": "Staff  may read records.", "topic": "access"},
        {"doc": "b", "ref": "p:1", "quote": "Staff may read records.", "topic": "access"},
        {"doc": "a", "ref": "p:2", "quote": "Records are kept for 30 days.", "topic": "retention"},
        {"doc": "b", "ref": "p:2", "quote": "Records are kept for 60 days.", "topic": "retention"},
    ]
    kept, removed = runtime._drop_unchanged(claims)
    assert removed == 2
    assert [c["topic"] for c in kept] == ["retention", "retention"]
    assert runtime._drop_unchanged(claims[:1]) == (claims[:1], 0)


def test_explicit_headings_become_topics():
    claims = [
        {"doc": "a", "ref": "p:1", "quote": "Parking permit price: Scope staff: 40 dollars.", "topic": "Staff parking permit price"},
        {"doc": "b", "ref": "p:1", "quote": "Parking permit price: Scope visitors: 15 dollars.", "topic": "Visitor parking permit price"},
        {"doc": "a", "ref": "p:2", "quote": "Records are kept for 30 days.", "topic": "retention"},
    ]
    topics = [c["topic"] for c in runtime._heading_topics(claims)]
    assert topics == ["parking permit price", "parking permit price", "retention"]


def test_auto_mode_routes_by_size(tmp_path):
    small = [{"id": "a", "sections": [{"ref": "p1", "text": "x" * 1000}]}] * 2
    assert runtime.choose_mode(small)[0] == "single"
    many = [{"id": str(i), "sections": [{"ref": "p1", "text": "x"}]} for i in range(3)]
    assert runtime.choose_mode(many)[0] == "parallel"
    big = [{"id": "a", "sections": [{"ref": "p1", "text": "x" * 250_000}]}] * 2
    assert runtime.choose_mode(big)[0] == "parallel"


def test_auto_mode_records_the_choice(tmp_path):
    files = []
    for name in ("a.txt", "b.txt"):
        path = tmp_path / name
        path.write_text("Visiting hours: Visits end at 8 pm.", encoding="utf-8")
        files.append(str(path))
    runtime.run(files, str(tmp_path / "run"), mode="auto", provider="mock")
    config = runtime.status(str(tmp_path / "run"))["config"]
    assert config["mode"] == "single"
    assert "one pass" in config["routed"]


def test_validate_aliases_accepts_known_labels_only():
    payload = {"documents": {"a": ["dose limit"], "b": ["daily maximum"]}}
    ok = {"aliases": [{"source": "daily maximum", "target": "dose limit"}]}
    assert runtime.validate_aliases(ok, payload) == {"daily maximum": "dose limit"}
    assert runtime.validate_aliases({"aliases": []}, payload) == {}
    bad = [
        {"aliases": [{"source": "dose limit", "target": "unseen"}]},
        {"aliases": [{"source": "unknown", "target": "dose limit"}]},
        {"aliases": [{"source": "daily maximum", "target": " "}]},
        {
            "aliases": [
                {"source": "daily maximum", "target": "dose limit"},
                {"source": "daily maximum", "target": "other"},
            ]
        },
        {"aliases": "daily maximum"},
        {},
    ]
    for result in bad:
        with pytest.raises(runtime.InvalidOutput):
            runtime.validate_aliases(result, payload)


def test_alignment_lets_differently_named_topics_match(tmp_path, monkeypatch):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records are kept for 30 days.")
    b.write_text("Storage period: Records are kept for 60 days.")

    class Aligning(MockProvider):
        def call(self, kind, payload):
            if kind == "align":
                return {"aliases": [{"source": "storage period", "target": "retention"}]}, 0
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Aligning())
    result = runtime.run(
        [str(a), str(b)], str(tmp_path / "work"), provider="mock", align_topics=True
    )
    assert result["state"] == "review"
    assert {t["kind"] for t in result["tasks"]} >= {"align", "match", "compare", "verify"}
    assert result["findings"]


def test_failed_alignment_does_not_stop_the_run(files, tmp_path, monkeypatch):
    class Broken(MockProvider):
        def call(self, kind, payload):
            if kind == "align":
                return {"aliases": "not a list"}, 0
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Broken())
    result = runtime.run(files, str(tmp_path / "work"), provider="mock", align_topics=True)
    align = next(t for t in result["tasks"] if t["kind"] == "align")
    assert align["status"] == "failed"
    assert result["state"] == "review"
    assert result["findings"]


def test_alignment_is_off_by_default(files, tmp_path):
    result = runtime.run(files, str(tmp_path / "work"), provider="mock")
    assert not any(t["kind"] == "align" for t in result["tasks"])


def test_agents_describe_roles_inputs_and_outputs(files, tmp_path):
    work = str(tmp_path / "work")
    runtime.run(files, work, provider="mock")
    board = runtime.agents(work)
    names = [a["name"] for a in board]
    assert "Extraction agent 1" in names and "Matcher 1" in names
    assert "Comparison agent 1" in names and "Verification agent 1" in names
    extract = next(a for a in board if a["kind"] == "extract")
    assert extract["status"] == "done" and extract["summary"].endswith("claims")
    assert "part 1 of" in extract["target"]
    verify = next(a for a in board if a["kind"] == "verify")
    assert "assessments" in verify["summary"] and verify["details"]
