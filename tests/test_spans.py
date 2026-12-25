"""Source span selection preserves original evidence and rejects invalid ranges."""

import json
from types import SimpleNamespace

import pytest

from claimscope import provider
from claimscope.spans import prepare, prepare_many, resolve, resolve_many


@pytest.fixture
def document():
    return {
        "id": "policy.txt",
        "sections": [
            {
                "ref": "paragraph:1",
                "text": "  Scope: staff.\nRecords last 30 days.  Exceptions apply.",
            },
            {"ref": "paragraph:2", "text": "Version 2 is effective in June."},
        ],
    }


def test_span_ranges_preserve_original_text(document):
    visible, index = prepare(document)
    first = visible["sections"][0]["spans"]
    assert [s["id"] for s in first] == ["s1", "s2", "s3"]
    selection = {
        "ref": "paragraph:1",
        "start": "s1",
        "end": "s3",
        "topic": "retention",
        "quote": "",
    }
    claim = resolve(selection, document, index)
    assert claim["quote"] == "Scope: staff.\nRecords last 30 days.  Exceptions apply."
    narrowed = resolve(dict(selection, quote="Records last 30 days."), document, index)
    assert narrowed["quote"] == "Records last 30 days."


@pytest.mark.parametrize(
    "change",
    [
        {"start": "s99"},
        {"start": "s3", "end": "s1"},
        {"end": "s4"},
        {"ref": "paragraph:2"},
        {"quote": "Records last 31 days."},
        {"topic": ""},
    ],
)
def test_invalid_span_selection(document, change):
    _, index = prepare(document)
    selection = {
        "ref": "paragraph:1",
        "start": "s1",
        "end": "s3",
        "topic": "retention",
        "quote": "",
        **change,
    }
    with pytest.raises(ValueError):
        resolve(selection, document, index)


def test_document_scoping(document):
    _, indexes = prepare_many([document])
    with pytest.raises(ValueError, match="Unknown document"):
        resolve_many({"doc": "other.txt"}, indexes)


def test_codex_resolves_model_spans_without_generated_quotes(document, monkeypatch):
    monkeypatch.setattr(provider, "enforce", lambda *args: None)
    selected = {"ref": "paragraph:1", "start": "s1", "end": "s2", "quote": "", "topic": "retention"}

    def execute(command, **kwargs):
        prompt = kwargs["input"]
        assert '"spans"' in prompt and '"s1"' in prompt
        events = [
            {
                "type": "item.completed",
                "item": {"type": "agent_message", "text": json.dumps({"claims": [selected]})},
            },
            {"type": "turn.completed", "usage": {"input_tokens": 4, "output_tokens": 2}},
        ]
        return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, events)))

    monkeypatch.setattr(provider.subprocess, "run", execute)
    result, usage = provider.CodexProvider().call("extract", document)
    assert result["claims"][0]["quote"] == "Scope: staff.\nRecords last 30 days."
    assert usage == {"input_tokens": 4, "output_tokens": 2}
