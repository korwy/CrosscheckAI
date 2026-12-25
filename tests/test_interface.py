import json

from typer.testing import CliRunner

from claimscope import cli


def test_analyze_and_status(monkeypatch, tmp_path):
    document = tmp_path / "source.txt"
    document.write_text("Example claim", encoding="utf-8")
    calls = []

    def run(paths, work, **options):
        calls.append((paths, work, options))
        return {"state": "review", "findings": []}

    monkeypatch.setattr(cli.runtime, "run", run)
    monkeypatch.setattr(cli.runtime, "status", lambda work: {"state": "review"})
    runner = CliRunner()
    work = tmp_path / "run"
    result = runner.invoke(cli.app, ["analyze", str(document), "--work", str(work), "--provider", "mock"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["state"] == "review"
    assert calls == [([str(document.resolve())], str(work), {"mode": "auto", "provider": "mock",
                                                          "max_workers": 4, "max_attempts": 2,
                                                          "token_budget": 2_000_000, "task_timeout": 120,
                                                          "max_tasks": 128, "max_calls": 256})]
    result = runner.invoke(cli.app, ["status", str(tmp_path)])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["state"] == "review"


def test_review_and_report_gate(monkeypatch, tmp_path):
    runner = CliRunner()
    decisions = []
    monkeypatch.setattr(cli.runtime, "decide", lambda *args: decisions.append(args) or {"ok": True})

    def blocked(work):
        raise ValueError("Review pending")

    monkeypatch.setattr(cli.runtime, "report", blocked)
    result = runner.invoke(cli.app, ["decide", str(tmp_path), "finding-1", "approved"])
    assert result.exit_code == 0
    assert decisions == [(str(tmp_path), "finding-1", "approved")]
    result = runner.invoke(cli.app, ["report", str(tmp_path)])
    assert result.exit_code == 1
    assert "Review pending" in result.output
    monkeypatch.setattr(cli.runtime, "report", lambda work: {"findings": []})
    output = tmp_path / "report.json"
    result = runner.invoke(cli.app, ["report", str(tmp_path), "--output", str(output)])
    assert result.exit_code == 0
    assert json.loads(output.read_text()) == {"findings": []}


def test_analyze_failure_exits_nonzero(monkeypatch, tmp_path):
    document = tmp_path / "source.txt"
    document.write_text("Example claim", encoding="utf-8")
    monkeypatch.setattr(cli.runtime, "run", lambda *args, **kwargs: {"state": "budget"})
    result = CliRunner().invoke(cli.app, ["analyze", str(document), "--work", str(tmp_path / "run")])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["state"] == "budget"
