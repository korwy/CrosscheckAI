"""Bounded extraction and targeted evidence recovery."""

from claimscope import runtime
from claimscope.chunking import extraction_chunks
from claimscope.provider import MockProvider, ProviderError, TransientProviderError


def test_chunk_addresses_and_limits():
    doc = {
        "id": "large.pdf",
        "sections": [
            {"ref": "page:1", "text": "Short sentence."},
            {"ref": "page:2", "text": "word " * 100},
            {"ref": "page:3", "text": "Final."},
        ],
    }
    chunks = extraction_chunks(doc, 40)
    assert chunks == extraction_chunks(doc, 40)
    assert all(sum(len(s["text"]) for s in c["sections"]) <= 40 for c in chunks)
    assert (
        "".join(s["text"] for c in chunks for s in c["sections"] if s["ref"] == "page:2")
        == doc["sections"][1]["text"]
    )
    assert len(extraction_chunks(doc, 1000)) == 1


def test_targeted_repair_and_checkpoint(tmp_path, monkeypatch):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records last 30 days.\n\nAccess: Staff may read.")
    b.write_text("Retention: Records last 60 days.\n\nAccess: Staff may read.")
    calls = []

    class Fault(MockProvider):
        def call(self, kind, payload):
            result, usage = super().call(kind, payload)
            if kind == "extract":
                calls.append((payload["id"], [s["ref"] for s in payload["sections"]]))
                if payload["id"] == "a.txt" and len(payload["sections"]) == 2:
                    result["claims"][0]["quote"] = "invented"
            return result, usage

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Fault())
    work = str(tmp_path / "work")
    result = runtime.run([str(a), str(b)], work, provider="mock")
    assert result["coverage"]["complete"]
    assert ("a.txt", ["paragraph:1"]) in calls
    assert len(calls) == 3
    runtime.run([str(a), str(b)], work, provider="mock")
    assert len(calls) == 3


def test_transient_chunk_failure_preserves_siblings(tmp_path, monkeypatch):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records last 30 days.")
    b.write_text("Retention: Records last 60 days.")

    class Fault(MockProvider):
        def call(self, kind, payload):
            if kind == "extract" and payload["id"] == "b.txt":
                raise TransientProviderError("timeout")
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Fault())
    result = runtime.run([str(a), str(b)], str(tmp_path / "work"), provider="mock", max_attempts=1)
    assert not result["coverage"]["complete"]
    assert result["coverage"]["warnings"][0]["code"] == "extraction_failed"


def test_auth_failure_fails_closed(tmp_path, monkeypatch):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records last 30 days.")
    b.write_text("Retention: Records last 60 days.")

    class Fault(MockProvider):
        def call(self, kind, payload):
            if kind == "extract" and payload["id"] == "b.txt":
                raise ProviderError("Authentication failed")
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Fault())
    result = runtime.run([str(a), str(b)], str(tmp_path / "work"), provider="mock")
    assert result["state"] == "failed"


def test_partial_resume_rebuilds_comparisons(tmp_path, monkeypatch):
    paths = []
    for name, days in (("a", 30), ("b", 60), ("c", 90)):
        path = tmp_path / f"{name}.txt"
        path.write_text(f"Retention: Records last {days} days.")
        paths.append(str(path))

    class Fault(MockProvider):
        def call(self, kind, payload):
            if kind == "extract" and payload["id"] == "c.txt":
                raise TransientProviderError("timeout")
            return super().call(kind, payload)

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Fault())
    work = str(tmp_path / "work")
    partial = runtime.run(paths, work, provider="mock", max_attempts=1)
    assert len(partial["findings"]) == 1
    import pytest

    with pytest.raises(ValueError, match="Incomplete coverage"):
        runtime.decide(work, partial["findings"][0]["id"], "approved")
    monkeypatch.setattr(runtime, "make_provider", lambda *args: MockProvider())
    resumed = runtime.run(paths, work, provider="mock", max_attempts=1)
    assert resumed["coverage"]["complete"]
    assert len(resumed["findings"]) == 3
    from claimscope.persistence import Store

    tasks = Store(work).tasks()
    assert sorted(t["attempts"] for t in tasks if t["kind"] == "extract") == [1, 1, 2]
    again = runtime.run(paths, work, provider="mock", max_attempts=1)
    assert len(again["findings"]) == 3


def test_repair_requires_each_warned_section(tmp_path, monkeypatch):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records last 30 days.\n\nAccess: Staff may read.")
    b.write_text("Retention: Records last 60 days.")

    class Fault(MockProvider):
        def call(self, kind, payload):
            result, usage = super().call(kind, payload)
            if kind == "extract" and payload["id"] == "a.txt":
                if len(payload["sections"]) == 2 and not getattr(self, "repaired", False):
                    self.repaired = True
                    for claim in result["claims"]:
                        claim["quote"] = "invented"
                else:
                    result["claims"] = result["claims"][:1]
            return result, usage

    monkeypatch.setattr(runtime, "make_provider", lambda *args: Fault())
    result = runtime.run(
        [str(a), str(b)], str(tmp_path / "work"), provider="mock", mode="sequential"
    )
    assert not result["coverage"]["complete"]
    assert {w["ref"] for w in result["coverage"]["warnings"]} == {"paragraph:2"}


def test_repair_keeps_successful_sections_but_unknown_warning_blocks(tmp_path, monkeypatch):
    import pytest

    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("Retention: Records last 30 days.\n\nAccess: Staff may read.")
    b.write_text("Retention: Records last 60 days.")

    class Fault(MockProvider):
        def __init__(self, unknown):
            self.unknown = unknown
            self.count = 0

        def call(self, kind, payload):
            result, usage = super().call(kind, payload)
            if kind == "extract" and payload["id"] == "a.txt":
                self.count += 1
                if self.count == 1:
                    for claim in result["claims"]:
                        claim["quote"] = "invented"
                else:
                    result["warnings"] = [
                        {
                            "code": "invalid_source_span",
                            "ref": None if self.unknown else "paragraph:1",
                        }
                    ]
                    result["claims"] = result["claims"][1:]
            return result, usage

    for unknown, expected in ((False, {"paragraph:1"}), (True, {None, "paragraph:1", "paragraph:2"})):
        monkeypatch.setattr(runtime, "make_provider", lambda *args, unknown=unknown: Fault(unknown))
        result = runtime.run(
            [str(a), str(b)], str(tmp_path / str(unknown)), provider="mock", mode="sequential"
        )
        assert {w["ref"] for w in result["coverage"]["warnings"]} == expected
        with pytest.raises(PermissionError):
            runtime.report(str(tmp_path / str(unknown)))


def test_extract_schema_requires_empty_quote():
    from claimscope.provider import EXTRACT_SCHEMA, INSTRUCTIONS

    assert EXTRACT_SCHEMA["properties"]["claims"]["items"]["properties"]["quote"]["enum"] == [""]
    assert "headers and footers" in INSTRUCTIONS["extract"]
