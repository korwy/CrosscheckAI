"""Coverage notices in the review workspace, without provider calls."""

import json
from concurrent.futures import Future
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from claimscope import runtime

UI = Path(__file__).resolve().parents[1] / "claimscope" / "ui.py"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    (tmp_path / "ui-inputs.json").write_text(
        json.dumps({"paths": ["a.txt", "b.txt"], "mode": "parallel", "provider": "mock"})
    )
    data = {
        "state": "review",
        "coverage": {
            "complete": False,
            "warnings": [
                {
                    "task_id": "extract-1",
                    "document": "a.txt",
                    "ref": "paragraph:2",
                    "code": "invalid_source_quote",
                }
            ],
        },
        "tasks": [{"id": "extract-1", "kind": "extract", "status": "done"}],
        "findings": [],
        "metrics": {},
    }
    monkeypatch.setattr(runtime, "status", lambda _: data)
    monkeypatch.setattr(runtime, "report", lambda _: {})
    monkeypatch.setattr(runtime, "run", lambda *a, **kw: pytest.fail("Unexpected analysis"))
    # Keep resource state local to each test.
    monkeypatch.setattr(st, "cache_resource", lambda fn: fn)
    # Allow for Streamlit startup on a cold runner, as in the full review test.
    app = AppTest.from_file(str(UI), default_timeout=20)
    app.session_state["selected_work"] = str(tmp_path)
    return app, data


def test_partial_coverage_identifies_sources(workspace):
    app, _ = workspace
    app.run()
    assert not app.exception
    assert any("coverage is incomplete" in w.value for w in app.warning)
    assert any("a.txt · paragraph:2" in t.value for t in app.text)
    assert not any(b.label == "Resume analysis" for b in app.button)


def test_transient_failure_offers_resume(workspace):
    app, data = workspace
    data["coverage"]["warnings"][0]["code"] = "extraction_failed"
    data["tasks"][0].update(status="failed", error="Transient provider failure: timeout")
    app.run()
    assert not app.exception
    assert any(b.label == "Resume analysis" for b in app.button)


def test_complete_coverage_has_no_warning(workspace):
    app, data = workspace
    data["coverage"] = {"complete": True, "warnings": []}
    app.run()
    assert not app.exception
    assert not app.warning


def test_running_analysis_hides_coverage_warning(workspace, monkeypatch):
    app, _ = workspace
    work = app.session_state["selected_work"]
    pending = Future()
    monkeypatch.setattr(st, "cache_resource", lambda fn: lambda: (None, {work: pending}))
    app.run()
    assert not app.exception
    assert not app.warning


@pytest.mark.parametrize("state", ["failed", "budget", "running", "review"])
def test_incomplete_or_failed_run_disables_approval(workspace, state):
    app, data = workspace
    data["state"] = state
    if state != "review":
        data["coverage"] = {"complete": True, "warnings": []}
    data["findings"] = [
        {
            "id": "one",
            "label": "AMBIGUOUS",
            "verified": True,
            "left": {"topic": "Entry"},
            "right": {},
            "decision": "pending",
        }
    ]
    app.run()
    assert not app.exception
    assert next(b for b in app.button if b.label == "Approve").disabled
    if state != "review":
        assert next(b for b in app.button if b.label == "Reject").disabled


def test_real_mock_review_and_export_in_streamlit(tmp_path, monkeypatch):
    paths = [str(UI.parents[1] / "datasets" / "smoke" / f"campus-{i}.txt") for i in (1, 2)]
    config = {"paths": paths, "mode": "parallel", "provider": "mock"}
    (tmp_path / "ui-inputs.json").write_text(json.dumps(config), encoding="utf-8")
    runtime.run(paths, str(tmp_path), mode="parallel", provider="mock")
    monkeypatch.setattr(st, "cache_resource", lambda fn: fn)
    app = AppTest.from_file(str(UI), default_timeout=20)
    app.session_state["selected_work"] = str(tmp_path)
    app.run()
    assert not app.exception
    assert not app.get("download_button")
    next(b for b in app.button if b.label == "Request review").click().run()
    assert any(f["flagged"] for f in runtime.status(str(tmp_path))["findings"])
    app.radio[0].set_value("Pending").run()
    for count in range(4):
        assert not app.get("download_button")
        next(b for b in app.button if b.label == "Approve").click().run()
        assert not app.exception
        assert (
            sum(f["decision"] == "approved" for f in runtime.status(str(tmp_path))["findings"])
            == count + 1
        )
    assert app.get("download_button")
    assert len(runtime.report(str(tmp_path))["findings"]) == 4
