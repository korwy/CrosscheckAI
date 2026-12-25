"""Checkpointed supervisor for evidence-grounded document comparison."""

from __future__ import annotations

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .chunking import extraction_chunks
from .errors import InvalidOutput, describe, diagnostic
from .hooks import enforce
from .ingestion import load_documents
from .matching import match
from .metrics import summarize
from .persistence import RunLock, Store
from .provider import LABELS, CodexProvider, MockProvider, ProviderError, TransientProviderError
from .verification import guard_agreement, validate


def digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:20]


def pair_id(left, right):
    return "f-" + digest(sorted([left, right], key=lambda c: (c["doc"], c["ref"], c["quote"])))


def make_provider(name, model, timeout):
    if name == "codex":
        return CodexProvider(model=model, timeout=timeout)
    if name == "mock":
        return MockProvider()
    raise ValueError("Provider must be codex or mock")


def validate_claims(claims, documents):
    if not isinstance(claims, list):
        raise InvalidOutput("Expected an array of claims with source references.")
    index = {d["id"]: {s["ref"]: s["text"] for s in d["sections"]} for d in documents}
    cleaned = []
    for c in claims:
        try:
            doc, ref, quote, topic = (c[k] for k in ("doc", "ref", "quote", "topic"))
            if not all(isinstance(v, str) and v.strip() for v in (doc, ref, quote, topic)):
                raise ValueError
            if quote not in index[doc][ref]:
                raise ValueError
            cleaned.append({"doc": doc, "ref": ref, "quote": quote, "topic": topic})
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError("Claim lacks a valid source quotation") from exc
    return list({digest(c): c for c in cleaned}.values())


def validate_assessments(result, pairs):
    assessments = result.get("assessments") if isinstance(result, dict) else None
    expected = {p["id"] for p in pairs}
    if not isinstance(assessments, list):
        raise InvalidOutput("Expected an assessments array.")
    if len(assessments) != len(expected):
        raise InvalidOutput(f"Expected {len(expected)} assessments, received {len(assessments)}.")
    seen: set[str] = set()
    for index, item in enumerate(assessments, 1):
        if not isinstance(item, dict) or set(item) != {"id", "label", "reason"}:
            raise InvalidOutput(f"Item {index} requires only id, label and reason.")
        key = item["id"]
        if not isinstance(key, str) or key not in expected or key in seen:
            raise InvalidOutput(f"Item {index} has a duplicate or unknown pair ID.")
        seen.add(key)
        if (
            item["label"] not in LABELS
            or not isinstance(item["reason"], str)
            or not item["reason"].strip()
        ):
            raise InvalidOutput(f"Item {index} needs an allowed label and nonempty reason.")
    return assessments


def validate_aliases(result, payload):
    aliases = result.get("aliases") if isinstance(result, dict) else None
    if not isinstance(aliases, list):
        raise InvalidOutput("Expected an aliases array.")
    known = {t for topics in payload["documents"].values() for t in topics}
    renames = {}
    seen = set()
    for entry in aliases:
        if not isinstance(entry, dict) or set(entry) != {"source", "target"}:
            raise InvalidOutput("Each alias needs a source and target.")
        source, target = entry["source"], entry["target"]
        if not all(isinstance(v, str) and v in known and v.strip() for v in (source, target)):
            raise InvalidOutput("Both alias labels must occur in the supplied topic list.")
        if source in seen:
            raise InvalidOutput("Each topic can be renamed only once.")
        seen.add(source)
        if source != target:
            renames[source] = target
    return renames


def reserve_tokens(kind, payload, provider):
    if provider == "mock" or kind == "match":
        return 0
    # The CLI reports usage only at turn completion. Reserve headroom for its system
    # prompt, input and output before admitting a call. Failed calls retain the reservation.
    return 65536 + 2 * len(json.dumps(payload, ensure_ascii=False).encode())


_HEADING = re.compile(r"^([A-Z][A-Za-z0-9 ,'/()-]{1,60}):\s+\S")


def _heading_topics(claims: list[dict]) -> list[dict]:
    """Use an explicit 'Heading: assertion' label as the claim topic.

    The extraction prompt asks workers to do this; the code enforces it so that
    the same heading in two documents always produces the same topic.
    """
    out = []
    for c in claims:
        m = _HEADING.match(c["quote"])
        out.append(dict(c, topic=m.group(1).lower()) if m else c)
    return out


def _drop_unchanged(claims: list[dict]) -> tuple[list[dict], int]:
    """Remove claims whose exact quotation appears in every other document.

    Text that is identical across all documents cannot disagree, so it is not
    sent to comparison workers. Returns the remaining claims and the number removed.
    """
    docs: dict[str, set[str]] = {}
    for c in claims:
        docs.setdefault(c["doc"], set()).add(" ".join(c["quote"].split()))
    if len(docs) < 2:
        return claims, 0
    shared = set.intersection(*docs.values())
    kept = [c for c in claims if " ".join(c["quote"].split()) not in shared]
    return kept, len(claims) - len(kept)


def _align_topics(store, schedule, deps, claims, max_tasks):
    """Let one worker map equivalent topic labels across documents before matching.

    Extraction workers see one document each, so they cannot agree on wording. The
    aligner sees every label and only renames topics; quotations are untouched. If it
    fails after its retries, matching proceeds with the original topics.
    """
    topics: dict[str, set[str]] = {}
    for c in claims:
        topics.setdefault(c["doc"], set()).add(c["topic"])
    if len(topics) < 2:
        return claims
    payload = {"documents": {doc: sorted(t) for doc, t in sorted(topics.items())}}
    id = "align-" + digest(payload)
    if len({t["id"] for t in store.tasks()} | {"match", id}) > max_tasks:
        raise ValueError(
            "Task limit exceeded before alignment. Raise max_tasks or split the input."
        )
    store.add(id, "align", deps, payload)
    store.put("active_alignment", id)
    if not schedule([id]):
        return claims
    task = next(t for t in store.tasks() if t["id"] == id)
    renames = task["result"]["renames"]
    return [dict(c, topic=renames.get(c["topic"], c["topic"])) for c in claims]


def _execute(store, task, provider, provider_name, budget, max_calls, max_attempts, documents):
    id, kind, payload = task["id"], task["kind"], task["payload"]
    reserve = reserve_tokens(kind, payload, provider_name)
    for attempt in range(max_attempts):
        if not store.start(id, reserve, budget, max_calls):
            return
        start = time.monotonic()
        tokens = input_tokens = output_tokens = 0
        try:
            if kind == "match":
                pairs = match(payload["claims"])
                result = {"pairs": [{"id": pair_id(l, r), "left": l, "right": r} for l, r in pairs]}
            else:
                result, usage = provider.call(kind, payload)
                if isinstance(usage, dict):
                    input_tokens = int(usage.get("input_tokens", 0))
                    output_tokens = int(usage.get("output_tokens", 0))
                    tokens = input_tokens + output_tokens
                else:
                    tokens = int(usage)
                if kind == "extract":
                    doc = payload["id"]
                    raw = result["claims"]
                    if not isinstance(raw, list):
                        raise InvalidOutput("Expected an array of claims with source references.")
                    warnings = list(result.get("warnings", []))
                    claims = []
                    refs = {s["ref"] for s in payload["sections"]}
                    for c in raw:
                        try:
                            claims.extend(validate_claims([dict(c, doc=doc)], [payload]))
                        except (ProviderError, TypeError, ValueError):
                            ref = c.get("ref") if isinstance(c, dict) else None
                            warnings.append(
                                {
                                    "code": "invalid_source_quote",
                                    "ref": ref if isinstance(ref, str) and ref in refs else None,
                                }
                            )
                    result = {"claims": list({digest(c): c for c in claims}.values())}
                    if warnings:
                        result["warnings"] = warnings
                elif kind == "single":
                    findings = result["findings"]
                    if not isinstance(findings, list):
                        raise InvalidOutput("Expected a findings array with two sources per item.")
                    warnings = list(result.get("warnings", []))
                    valid = []
                    for finding in findings:
                        errors = validate(finding, documents)
                        if errors:
                            warnings.append(
                                {"code": "invalid_evidence", "detail": "; ".join(errors)}
                            )
                        else:
                            valid.append(finding)
                    result = {"findings": valid}
                    if warnings:
                        result["warnings"] = warnings
                elif kind == "align":
                    result = {"renames": validate_aliases(result, payload)}
                else:
                    result = {"assessments": validate_assessments(result, payload["pairs"])}
            store.finish(
                id,
                result,
                time.monotonic() - start,
                tokens,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            return
        except Exception as exc:  # noqa: BLE001 - checkpoint unexpected worker failures
            # A failed external invocation may have spent its entire reservation.
            charged = tokens if tokens else reserve
            error = describe(exc, kind)
            store.finish(
                id,
                None,
                time.monotonic() - start,
                charged,
                error,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_tokens=reserve if not tokens else 0,
            )
            if not isinstance(exc, TransientProviderError) or attempt + 1 == max_attempts:
                return
            time.sleep(min(0.1 * (2**attempt), 2))


def _schedule(
    store, ids, provider, provider_name, budget, max_calls, max_attempts, workers, documents, notify
):
    tasks = {t["id"]: t for t in store.tasks()}
    pending = [tasks[id] for id in ids if tasks[id]["status"] != "done"]
    if not pending:
        return True
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                _execute,
                store,
                t,
                provider,
                provider_name,
                budget,
                max_calls,
                max_attempts,
                documents,
            )
            for t in pending
        ]
        for future in as_completed(futures):
            future.result()
            if notify:
                notify(_snapshot(store))
    tasks = {t["id"]: t for t in store.tasks()}
    return all(tasks[id]["status"] == "done" for id in ids)


def _evidence_window(text: str, quotes: set[str], radius: int = 350) -> str:
    """Merge overlapping source windows. Preserve the heading and complete quoted text."""
    if len(text) <= 1200:
        return text
    windows = [(0, min(160, len(text)))]
    for quote in quotes:
        start = text.find(quote)
        if start < 0 or not quote:
            return text
        # Repeated short quotes are ambiguous. Preserve all occurrences and context.
        while start >= 0:
            lo = max(0, start - radius)
            hi = min(len(text), start + len(quote) + radius)
            boundary = max(
                text.rfind(". ", max(0, lo - 160), lo), text.rfind("\n", max(0, lo - 160), lo)
            )
            if boundary >= 0:
                lo = boundary + 1
            tail = re.search(r"[.!?](?:\s|$)|\n", text[hi : hi + 160])
            if tail:
                hi += tail.end()
            windows.append((lo, hi))
            if len(windows) > 96:
                return text
            start = text.find(quote, start + 1)
    merged: list[tuple[int, int]] = []
    for lo, hi in sorted(windows):
        if merged and lo <= merged[-1][1] + 32:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    excerpt = "\n[Excerpt boundary]\n".join(text[a:b] for a, b in merged)
    return excerpt if len(excerpt) < len(text) else text


def _batch_payload(pairs, documents):
    refs: dict[tuple[str, str], set[str]] = {}
    for pair in pairs:
        for side in ("left", "right"):
            claim = pair[side]
            refs.setdefault((claim["doc"], claim["ref"]), set()).add(claim["quote"])
    docs = []
    for doc in documents:
        sections = []
        for section in doc["sections"]:
            quotes = refs.get((doc["id"], section["ref"]))
            if quotes:
                sections.append(
                    {"ref": section["ref"], "text": _evidence_window(section["text"], quotes)}
                )
        if sections:
            docs.append({"id": doc["id"], "sections": sections})
    return {"pairs": pairs, "documents": docs}


SINGLE_PASS_MAX_DOCUMENTS = 2
SINGLE_PASS_MAX_CHARS = 400_000


def choose_mode(documents: list[dict[str, Any]]) -> tuple[str, str]:
    """Route a run: one pass for a small comparison, parallel workers for many documents."""
    chars = sum(len(x["text"]) for d in documents for x in d["sections"])
    if len(documents) <= SINGLE_PASS_MAX_DOCUMENTS and chars <= SINGLE_PASS_MAX_CHARS:
        return "single", f"{len(documents)} documents, {chars:,} characters: one pass is enough"
    return "parallel", f"{len(documents)} documents, {chars:,} characters: parallel workers"


def run(paths: list[str], work: str, mode="parallel", provider="codex", on_update=None, **options):
    if mode not in ("auto", "single", "sequential", "parallel"):
        raise ValueError("Mode must be auto, single, sequential or parallel")
    if provider not in ("codex", "mock"):
        raise ValueError("Provider must be codex or mock")
    workers = int(options.get("max_workers", 4))
    align = bool(options.get("align_topics", False))
    attempts = int(options.get("max_attempts", 2))
    timeout = int(options.get("task_timeout", 120))
    max_tasks = int(options.get("max_tasks", 128))
    max_calls = int(options.get("max_calls", 256))
    budget = options.get("token_budget")
    model = options.get("model", "gpt-6-luna")
    if min(workers, attempts, timeout, max_tasks, max_calls) < 1 or (
        budget is not None and budget < 0
    ):
        raise ValueError(
            "Workers, attempts and timeout must be positive; budget must be nonnegative"
        )
    documents = load_documents(paths)
    if len(documents) < 2:
        raise ValueError("At least two documents are required")
    routed = None
    if mode == "auto":
        mode, routed = choose_mode(documents)
    fingerprint = digest(
        {"documents": documents, "mode": mode, "provider": provider, "model": model}
    )
    with RunLock(work):
        store = Store(work)
        prior = store.get("fingerprint")
        if prior and prior != fingerprint:
            raise ValueError("Workspace belongs to different inputs or configuration")
        if prior and bool(store.get("config", {}).get("align_topics", False)) != align:
            raise ValueError("Topic alignment changed. Start a new workspace.")
        store.put("fingerprint", fingerprint)
        store.put("documents", documents)
        store.put(
            "config",
            {
                "mode": mode,
                "routed": routed,
                "provider": provider,
                "model": model,
                "token_budget": budget,
                "max_tasks": max_tasks,
                "max_calls": max_calls,
                "max_attempts": attempts,
                "max_workers": workers if mode == "parallel" else 1,
                "task_timeout": timeout,
                "align_topics": align,
                "max_turns_per_call": 1,
                "recursion_depth": 0,
            },
        )
        store.put("state", "running")
        store.recover()
        # Preserve old checkpoints and their usage, but exclude old derived results
        # until the current extraction has been planned.
        store.put("active_comparisons", [])
        store.put("active_extractions", [])
        store.put("workflow_version", 3)
        store.put("started", time.time())
        base_elapsed = store.get("elapsed", 0)
        instance = make_provider(provider, model, timeout)
        concurrency = workers if mode == "parallel" else 1

        def schedule(ids, limit=None):
            return _schedule(
                store,
                ids,
                instance,
                provider,
                budget,
                max_calls,
                attempts if limit is None else limit,
                concurrency,
                documents,
                on_update,
            )

        try:
            if len(store.tasks()) > max_tasks:
                raise ValueError(
                    "Existing tasks exceed max_tasks. Restore the previous task limit."
                )
            if mode == "single":
                store.add("single", "single", [], documents)
                success = schedule(["single"])
            else:
                chunks = [chunk for doc in documents for chunk in extraction_chunks(doc)]
                if len(chunks) + 1 > max_tasks:
                    raise ValueError("Task limit exceeded before extraction")
                extract_ids = []
                cached = {
                    digest(t["payload"]): t["id"]
                    for t in store.tasks()
                    if t["kind"] == "extract"
                    and not t["id"].startswith("repair-")
                    and not t["deps"]
                }
                for chunk in chunks:
                    id = cached.get(digest(chunk), "extract-" + digest(chunk))
                    store.add(id, "extract", [], chunk)
                    extract_ids.append(id)
                store.put("active_extractions", extract_ids)
                success = schedule(extract_ids)
                if not success:
                    tasks = {t["id"]: t for t in store.tasks()}
                    success = all(
                        tasks[id]["status"] == "done"
                        or (
                            tasks[id]["status"] == "failed"
                            and (tasks[id]["error"] or "").startswith("Transient provider failure:")
                        )
                        for id in extract_ids
                    )
                    if success:
                        extract_ids = [id for id in extract_ids if tasks[id]["status"] == "done"]
                repair_ids = []
                if success:
                    tasks = {t["id"]: t for t in store.tasks()}
                    for source in extract_ids:
                        task = tasks[source]
                        warnings = task["result"].get("warnings", [])
                        rid = "repair-" + digest(source)
                        if rid in tasks and tasks[rid]["status"] == "done":
                            repair_ids.append(rid)
                            continue
                        if attempts <= 1 or not warnings or task["attempts"] >= attempts:
                            continue
                        refs = {w.get("ref") for w in warnings}
                        payload = task["payload"]
                        sections = [s for s in payload["sections"] if s["ref"] in refs]
                        if None in refs:
                            sections = payload["sections"]
                        if not sections:
                            continue
                        existing = {t["id"] for t in store.tasks()}
                        if rid in existing:
                            prior_repair = tasks[rid]
                            if prior_repair["attempts"] and prior_repair["status"] != "done":
                                continue
                        elif len(existing | {"match"}) >= max_tasks:
                            continue
                        store.add(
                            rid, "extract", [source], {"id": payload["id"], "sections": sections}
                        )
                        repair_ids.append(rid)
                    if repair_ids:
                        repaired_ok = schedule(repair_ids, limit=1)
                        tasks = {t["id"]: t for t in store.tasks()}
                        if not repaired_ok:
                            success = all(
                                tasks[id]["status"] == "done"
                                or (
                                    tasks[id]["status"] == "failed"
                                    and (tasks[id]["error"] or "").startswith(
                                        "Transient provider failure:"
                                    )
                                )
                                for id in repair_ids
                            )
                        extract_ids.extend(id for id in repair_ids if tasks[id]["status"] == "done")
                    store.put(
                        "active_extractions",
                        list(dict.fromkeys(store.get("active_extractions", []) + repair_ids)),
                    )
                if success:
                    tasks = {t["id"]: t for t in store.tasks()}
                    unique = {
                        digest(c): c for id in extract_ids for c in tasks[id]["result"]["claims"]
                    }
                    claims = [unique[k] for k in sorted(unique)]
                    if not claims:
                        success = False
                    else:
                        claims, unchanged = _drop_unchanged(claims)
                        claims = _heading_topics(claims)
                        match_deps = list(extract_ids)
                        if align:
                            store.put("active_alignment", None)
                            claims = _align_topics(store, schedule, extract_ids, claims, max_tasks)
                            alignment = store.get("active_alignment")
                            if alignment:
                                match_deps.append(alignment)
                        store.put("unchanged_claims", unchanged)
                        store.refresh_match(match_deps, {"claims": claims})
                        success = schedule(["match"])
                if success:
                    tasks = {t["id"]: t for t in store.tasks()}
                    pairs = tasks["match"]["result"]["pairs"]
                    groups: dict[tuple[str, str], list[dict]] = {}
                    for p in pairs:
                        key = tuple(sorted((p["left"]["doc"], p["right"]["doc"])))
                        groups.setdefault(key, []).append(p)
                    existing_ids = {t["id"] for t in store.tasks()}
                    planned_ids = {"match"}
                    for key, group in groups.items():
                        for i in range(0, len(group), 40):
                            suffix = digest(_batch_payload(group[i : i + 40], documents))
                            planned_ids.update(("compare-" + suffix, "verify-" + suffix))
                    if len(existing_ids | planned_ids) > max_tasks:
                        raise ValueError("Task limit exceeded before comparison")
                    ids = []
                    for key, group in sorted(groups.items()):
                        for i in range(0, len(group), 40):
                            batch = group[i : i + 40]
                            payload = _batch_payload(batch, documents)
                            suffix = digest(payload)
                            for kind in ("compare", "verify"):
                                id = kind + "-" + suffix
                                store.add(id, kind, ["match"], payload)
                                ids.append(id)
                    store.put("active_comparisons", ids)
                    success = schedule(ids)
            tasks = store.tasks()
            if not success:
                state = "budget" if any(t["status"] == "blocked" for t in tasks) else "failed"
            else:
                state = "review"
            store.put("state", state)
        finally:
            store.put("elapsed", base_elapsed + time.time() - store.get("started"))
            store.put("started", None)
            if store.get("state") == "running":
                store.put("state", "failed")
        result = _snapshot(store)
        if on_update:
            on_update(result)
        return result


def _review_key(finding):
    fields = (
        "id",
        "left",
        "right",
        "label",
        "reason",
        "verification",
        "verified",
        "original_reason",
    )
    return "decision-" + digest({key: finding.get(key) for key in fields})


def _snapshot(store):
    tasks = store.tasks()
    documents = store.get("documents", [])
    decisions = store.decisions()
    store_version = store.get("workflow_version", 1)
    findings = {}
    compare: dict[str, dict] = {}
    verify: dict[str, dict] = {}
    pairs = {}
    active = store.get("active_comparisons")
    active_extractions = store.get("active_extractions")
    extraction_tasks = [
        t
        for t in tasks
        if t["kind"] == "extract" and (active_extractions is None or t["id"] in active_extractions)
    ]
    for t in tasks:
        if t["kind"] == "single" and t["status"] == "done":
            for f in t["result"]["findings"]:
                id = pair_id(f["left"], f["right"])
                findings[id] = dict(
                    f,
                    id=id,
                    verified=not validate(f, documents),
                    verification="Local provenance validation",
                )
        if t["kind"] in ("compare", "verify") and (active is None or t["id"] in active):
            for p in t["payload"]["pairs"]:
                pairs[p["id"]] = p
            if t["status"] == "done":
                target = compare if t["kind"] == "compare" else verify
                target.update({a["id"]: a for a in t["result"]["assessments"]})
    for id, p in pairs.items():
        if id not in compare:
            continue
        a, b = compare[id], verify.get(id)
        f = {
            "id": id,
            "left": p["left"],
            "right": p["right"],
            "label": a["label"],
            "reason": a["reason"],
            "verified": False,
        }
        if b:
            if a["label"] != b["label"]:
                f["label"] = "AMBIGUOUS"
                f["reason"] = f"Independent assessments differ. {a['reason']} / {b['reason']}"
            f["verification"] = b["reason"]
            f["verified"] = not validate(f, documents) and not validate(
                dict(f, label=b["label"], reason=b["reason"]), documents
            )
        findings[id] = f
    for id, f in findings.items():
        if f["verified"]:
            f = findings[id] = guard_agreement(f)
        review_id = _review_key(f)
        decision = decisions.get(review_id, "pending")
        if store_version < 3 and "proposed_label" not in f:
            decision = decisions.get(review_id, decisions.get(id, "pending"))
        f["flagged"] = decision == "review"
        f["decision"] = "pending" if decision == "review" else decision
    repairs = {
        t["deps"][0]: t
        for t in extraction_tasks
        if t["id"].startswith("repair-") and t["status"] == "done"
    }
    coverage_warnings = []
    for task in tasks:
        if task["kind"] != "single":
            continue
        if task["status"] != "done":
            coverage_warnings.append({"task_id": task["id"], "code": "single_failed"})
            continue
        for warning in task["result"].get("warnings", []):
            coverage_warnings.append({**warning, "task_id": task["id"]})
    for t in extraction_tasks:
        if t["status"] != "done":
            continue
        repair = repairs.get(t["id"])
        covered = {c["ref"] for c in repair["result"].get("claims", [])} if repair else set()
        repair_warnings = repair["result"].get("warnings", []) if repair else []
        warned_refs = {w.get("ref") for w in repair_warnings}
        if None in warned_refs:
            covered.clear()
        else:
            covered.difference_update(warned_refs)
        required = {s["ref"] for s in t["payload"]["sections"]}
        for warning in t["result"].get("warnings", []):
            ref = warning.get("ref")
            if repair and (ref in covered if ref is not None else required <= covered):
                continue
            coverage_warnings.append(
                {"task_id": t["id"], "document": t["payload"]["id"], **warning}
            )
    coverage_warnings.extend(
        {
            "task_id": t["id"],
            "document": t["payload"]["id"],
            "code": "extraction_failed",
            "ref": None,
        }
        for t in extraction_tasks
        if t["status"] != "done"
    )
    if extraction_tasks and not any(
        t["status"] == "done" and t["result"].get("claims") for t in extraction_tasks
    ):
        coverage_warnings.append({"code": "no_valid_claims", "ref": None})
    state = store.get("state", "new")
    if (
        state == "review"
        and not coverage_warnings
        and all(
            f["decision"] == "rejected" or (f["verified"] and f["decision"] == "approved")
            for f in findings.values()
        )
    ):
        state = "complete"
    elapsed = store.get("elapsed", 0)
    started = store.get("started")
    if started:
        elapsed += time.time() - started
    return {
        "state": state,
        "diagnostics": [issue for t in tasks if (issue := diagnostic(t))],
        "coverage": {
            "complete": not coverage_warnings
            and all(t["status"] == "done" for t in extraction_tasks),
            "warnings": coverage_warnings,
        },
        "tasks": [
            {
                k: t[k]
                for k in (
                    "id",
                    "kind",
                    "status",
                    "seconds",
                    "attempts",
                    "tokens",
                    "input_tokens",
                    "output_tokens",
                    "estimated_tokens",
                    "error",
                    "deps",
                )
            }
            for t in tasks
        ],
        "findings": list(findings.values()),
        "config": store.get("config"),
        "metrics": summarize(tasks, elapsed),
    }


def status(work: str):
    if not (Path(work) / "claimscope.sqlite3").is_file():
        raise ValueError("Workspace does not contain a CrosscheckAI run")
    return _snapshot(Store(work))


AGENT_ROLES = {
    "single": "Single agent",
    "extract": "Extraction agent",
    "repair": "Repair agent",
    "align": "Alignment agent",
    "match": "Matcher",
    "compare": "Comparison agent",
    "verify": "Verification agent",
}


def _short(name: str) -> str:
    return Path(name).stem


def _label_counts(items) -> str:
    counts: dict[str, int] = {}
    for item in items:
        counts[item.get("label", "?")] = counts.get(item.get("label", "?"), 0) + 1
    return ", ".join(f"{n} {label}" for label, n in sorted(counts.items(), key=lambda x: -x[1]))


def agents(work: str) -> list[dict]:
    """Describe each agent task for display: its role, its input and what it produced."""
    if not (Path(work) / "claimscope.sqlite3").is_file():
        raise ValueError("Workspace does not contain a CrosscheckAI run")
    store = Store(work)
    tasks = store.tasks()
    active_x = store.get("active_extractions")
    active_c = store.get("active_comparisons")
    parts: dict[str, list[str]] = {}
    for t in tasks:
        if (
            t["kind"] == "extract"
            and not t["id"].startswith("repair-")
            and (active_x is None or t["id"] in active_x)
        ):
            parts.setdefault(t["payload"]["id"], []).append(t["id"])
    numbers: dict[str, int] = {}
    out = []
    for t in tasks:
        kind = t["kind"]
        payload = t["payload"] or {}
        result = t["result"] or {}
        if kind == "extract" and active_x is not None and t["id"] not in active_x:
            continue
        if kind in ("compare", "verify") and active_c is not None and t["id"] not in active_c:
            continue
        role_key = "repair" if t["id"].startswith("repair-") else kind
        numbers[role_key] = numbers.get(role_key, 0) + 1
        details: list[str] = []
        summary = ""
        if kind == "extract":
            doc = payload.get("id", "")
            refs = [s["ref"] for s in payload.get("sections", [])]
            span = refs[0] if len(refs) == 1 else f"{refs[0]} to {refs[-1]}" if refs else ""
            if role_key == "repair":
                target = f"{_short(doc)} · repair · {span}"
            else:
                ids = parts.get(doc, [])
                index = ids.index(t["id"]) + 1 if t["id"] in ids else 1
                target = f"{_short(doc)} · part {index} of {max(len(ids), 1)} · {span}"
            claims = result.get("claims", [])
            summary = f"{len(claims)} claims"
            details = [f'{c["topic"]}: "{" ".join(c["quote"].split())[:140]}"' for c in claims]
        elif kind == "single":
            target = f"{len(payload)} documents"
            summary = f"{len(result.get('findings', []))} findings"
        elif kind == "match":
            target = f"{len(payload.get('claims', []))} claims from all documents"
            pairs = result.get("pairs", [])
            summary = f"{len(pairs)} candidate pairs"
            details = [
                f"{_short(p['left']['doc'])}: {p['left']['topic']} <> "
                f"{_short(p['right']['doc'])}: {p['right']['topic']}"
                for p in pairs
            ]
        elif kind == "align":
            documents = payload.get("documents", {})
            target = f"{sum(len(v) for v in documents.values())} topic labels"
            renames = result.get("renames", {})
            summary = f"{len(renames)} topics renamed"
            details = [f"{a} > {b}" for a, b in renames.items()]
        else:
            pairs = {p["id"]: p for p in payload.get("pairs", [])}
            target = f"batch {numbers[role_key]} · {len(pairs)} claim pairs"
            assessments = result.get("assessments", [])
            summary = f"{len(assessments)} assessments: {_label_counts(assessments)}"
            for a in assessments:
                topic = pairs.get(a["id"], {}).get("left", {}).get("topic", "")
                details.append(f"{a['label']} · {topic} · {' '.join(a['reason'].split())[:160]}")
        out.append(
            {
                "id": t["id"],
                "kind": kind,
                "stage": "extract" if kind == "extract" else kind,
                "name": f"{AGENT_ROLES[role_key]} {numbers[role_key]}",
                "target": target,
                "status": t["status"],
                "seconds": t["seconds"],
                "attempts": t["attempts"],
                "error": t["error"],
                "summary": summary if t["status"] == "done" else "",
                "details": details if t["status"] == "done" else [],
            }
        )
    return out


def decide(work: str, finding_id: str, decision: str):
    if decision not in ("approved", "rejected", "review"):
        raise ValueError("Decision must be approved, rejected or review")
    if not (Path(work) / "claimscope.sqlite3").is_file():
        raise ValueError("Workspace does not contain a CrosscheckAI run")
    with RunLock(work):
        store = Store(work)
        snapshot = _snapshot(store)
        if snapshot["state"] not in {"review", "complete"}:
            raise ValueError(
                "Review is unavailable. Resolve the run status before recording a decision."
            )
        finding = next((f for f in snapshot["findings"] if f["id"] == finding_id), None)
        if not finding:
            raise ValueError("Finding is missing")
        if decision == "approved" and not snapshot["coverage"]["complete"]:
            raise ValueError("Incomplete coverage cannot be approved")
        if not finding["verified"] and decision != "rejected":
            raise ValueError("An unverified finding can only be rejected")
        store.decide(_review_key(finding), decision)
        return _snapshot(store)


def report(work: str):
    if not (Path(work) / "claimscope.sqlite3").is_file():
        raise ValueError("Workspace does not contain a CrosscheckAI run")
    with RunLock(work):
        snapshot = status(work)
        enforce("stop", snapshot)
    return {
        "findings": [f for f in snapshot["findings"] if f["decision"] == "approved"],
        "metrics": snapshot["metrics"],
        "state": snapshot["state"],
        "coverage": snapshot["coverage"],
    }
