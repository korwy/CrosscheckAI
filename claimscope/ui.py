"""Streamlit workspace for reviewing document claims."""

from __future__ import annotations

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from claimscope import runtime

st.set_page_config(page_title="CrosscheckAI", layout="wide")


@st.cache_resource
def jobs():
    return ThreadPoolExecutor(max_workers=4), {}


def home() -> Path:
    path = Path(os.environ.get("CLAIMSCOPE_HOME", ".claimscope/runs")).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def launch(work: Path, config: dict) -> None:
    executor, running = jobs()
    key = str(work)
    if key in running and not running[key].done():
        return
    running[key] = executor.submit(
        runtime.run,
        config["paths"],
        key,
        mode=config["mode"],
        provider=config["provider"],
        token_budget=8_000_000,
        max_tasks=128,
        max_calls=256,
        max_workers=8,
    )


def save_uploads(files, mode: str, provider: str) -> Path:
    work = home() / uuid.uuid4().hex[:12]
    work.mkdir()
    paths = []
    for index, file in enumerate(files):
        folder = work / "uploads" / str(index)
        folder.mkdir(parents=True)
        path = folder / Path(file.name).name
        path.write_bytes(file.getvalue())
        paths.append(str(path))
    config = {"paths": paths, "mode": mode, "provider": provider}
    (work / "ui-inputs.json").write_text(json.dumps(config), encoding="utf-8")
    launch(work, config)
    return work


st.markdown(
    f"<style>{Path(__file__).with_name('workspace.css').read_text(encoding='utf-8')}</style>",
    unsafe_allow_html=True,
)
st.markdown(
    """
<div class="masthead"><span class="brand-name">CrosscheckAI</span></div>
""",
    unsafe_allow_html=True,
)


def saved_runs():
    return sorted(
        (p for p in home().iterdir() if (p / "ui-inputs.json").is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def run_name(path: Path) -> str:
    try:
        config = json.loads((path / "ui-inputs.json").read_text(encoding="utf-8"))
        return " / ".join(Path(p).name for p in config["paths"])
    except (OSError, ValueError, KeyError):
        return path.name


def new_analysis():
    st.session_state.pop("selected_work", None)


STAGES = [
    ("extract", "Extraction"),
    ("align", "Alignment"),
    ("match", "Matching"),
    ("compare", "Comparison"),
    ("verify", "Verification"),
]
STATE_CLASS = {"done": "done", "running": "running", "failed": "failed", "blocked": "failed"}


def render_agents(work: Path, metrics: dict, busy: bool) -> None:
    try:
        board = runtime.agents(str(work))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        return
    if not board:
        return
    working = sum(a["status"] == "running" for a in board)
    waiting = sum(a["status"] == "pending" for a in board)
    done = sum(a["status"] == "done" for a in board)
    st.subheader("Agents")
    st.caption(f"Working now: {working} · Waiting: {waiting} · Done: {done}")
    stages = [(key, title) for key, title in STAGES if any(a["stage"] == key for a in board)]
    columns = []
    for key, title in stages:
        members = [a for a in board if a["stage"] == key]
        tiles = []
        for a in members:
            css = STATE_CLASS.get(a["status"], "pending")
            if a["status"] == "running":
                state = "Working"
            elif a["status"] == "done":
                state = f"Done in {a['seconds'] or 0:.0f} s · {a['summary']}"
            elif a["status"] in ("failed", "blocked"):
                state = f"Failed · {a['error'] or 'unknown error'}"
            else:
                state = "Waiting"
            if a["attempts"] and a["attempts"] > 1:
                state += f" · attempt {a['attempts']}"
            tiles.append(
                f'<div class="agent {css}"><div class="agent-name">{escape(a["name"])}</div>'
                f'<div class="agent-target">{escape(a["target"])}</div>'
                f'<div class="agent-state">{escape(state)}</div></div>'
            )
        columns.append(
            f'<div class="stage"><div class="stage-title">{escape(title)} · {len(members)}</div>'
            + "".join(tiles)
            + "</div>"
        )
    st.markdown(
        f'<div class="board" style="--cols:{len(stages)}">' + "".join(columns) + "</div>",
        unsafe_allow_html=True,
    )
    elapsed = metrics.get("elapsed_seconds") or 0
    serial = metrics.get("task_seconds") or 0
    if not busy and elapsed > 0 and serial > 0:
        st.markdown(
            f'<p class="speedup">{len(board)} agent tasks · {elapsed:.0f} s elapsed · '
            f"{serial:.0f} s summed task time · "
            f"<strong>{serial / elapsed:.1f}× estimated speedup</strong></p>",
            unsafe_allow_html=True,
        )
    finished = [a for a in board if a["status"] == "done"]
    if finished:
        names = {f"{a['name']} · {a['target']}": a for a in finished}
        chosen = st.selectbox("Inspect an agent's output", list(names), key=f"agent-{work.name}")
        agent = names[chosen]
        st.markdown(f"**{agent['name']}** · {agent['target']} · {agent['summary']}")
        lines = agent["details"][:15]
        if lines:
            st.markdown(
                '<ul class="agent-output">'
                + "".join(f"<li>{escape(line)}</li>" for line in lines)
                + "</ul>",
                unsafe_allow_html=True,
            )
        if len(agent["details"]) > 15:
            st.caption(f"Showing 15 of {len(agent['details'])} items.")


if "selected_work" not in st.session_state:
    st.title("Compare documents")
    st.markdown(
        '<p class="intro">Upload two or more documents. Agents compare their claims in '
        "parallel, every finding quotes its source, and you decide what goes into the "
        "report.</p>",
        unsafe_allow_html=True,
    )
    st.subheader("Documents")
    st.caption("Choose at least two PDF, Word or text files.")
    files: list[UploadedFile] = list(
        st.file_uploader(
            "Upload documents",
            type=["pdf", "docx", "txt"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )
    )
    # Analyses always run parallel agents on Codex; tests may switch the provider.
    provider = os.environ.get("CROSSCHECKAI_PROVIDER", "codex")
    st.caption(
        "Local mock · synthetic examples only"
        if provider == "mock"
        else "Codex · document excerpts go to the model service"
    )
    if st.button("Start analysis", type="primary", disabled=len(files) < 2):
        work = save_uploads(files, "parallel", provider)
        st.session_state.selected_work = str(work)
        st.rerun()
    st.markdown(
        """
<div class="flow">
<div class="flow-step"><div class="flow-num">01</div><div class="flow-title">Upload</div><div class="flow-text">Two or more PDF, Word or text files.</div></div>
<div class="flow-step"><div class="flow-num">02</div><div class="flow-title">Parallel agents</div><div class="flow-text">Agents read the documents at the same time and compare their claims.</div></div>
<div class="flow-step"><div class="flow-num">03</div><div class="flow-title">Evidence check</div><div class="flow-text">An independent check confirms every quote exists in its source.</div></div>
<div class="flow-step"><div class="flow-num">04</div><div class="flow-title">Your review</div><div class="flow-text">Approve, reject or flag each finding.</div></div>
<div class="flow-step"><div class="flow-num">05</div><div class="flow-title">Report</div><div class="flow-text">Export opens once every finding has a decision.</div></div>
</div>
""",
        unsafe_allow_html=True,
    )
    saved = saved_runs()
    if saved:
        st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
        st.subheader("Saved runs")
        lookup = {p.name: p for p in saved}
        chosen = st.selectbox(
            "Select a saved run",
            [""] + list(lookup),
            format_func=lambda x: f"{run_name(lookup[x])} · {x[:6]}" if x else "Select a run",
        )
        if st.button("Open run", disabled=not chosen):
            st.session_state.selected_work = str(lookup[chosen])
            st.rerun()

if "selected_work" in st.session_state:
    work = Path(st.session_state.selected_work)
    config = json.loads((work / "ui-inputs.json").read_text(encoding="utf-8"))
    title, action = st.columns([3, 1], vertical_alignment="center")
    with title:
        st.markdown('<h1 class="review-title">Evidence review</h1>', unsafe_allow_html=True)
        st.caption(run_name(work))
    with action:
        st.button("New analysis", on_click=new_analysis)
    _, running = jobs()
    future = running.get(str(work))
    polling = future is not None and not future.done()

    @st.fragment(run_every="2s" if polling else None)
    def workspace():
        busy = future is not None and not future.done()
        if polling and not busy:
            st.rerun()
        if future is not None and future.done() and future.exception():
            st.error(f"Analysis failed: {future.exception()}")
        try:
            data = runtime.status(str(work))
        except (OSError, ValueError, RuntimeError) as exc:
            if busy:
                st.info("Starting analysis…")
            else:
                st.warning(f"Saved progress unavailable: {exc}")
                if st.button("Resume analysis"):
                    launch(work, config)
                    st.rerun()
            return
        state = data.get("state", "unknown")
        tasks = data.get("tasks", [])
        findings = data.get("findings", [])
        metrics = data.get("metrics", {})
        reviewed = sum(f.get("decision") in {"approved", "rejected"} for f in findings)
        st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
        st.markdown(f"**Status** · {state.title()}")
        if busy:
            completed = sum(t.get("status") == "done" for t in tasks)
            st.progress(
                completed / max(len(tasks), 1), text=f"{completed} of {len(tasks)} tasks complete"
            )
        else:
            st.caption(f"{reviewed} of {len(findings)} findings reviewed")
        render_agents(work, metrics, busy)
        coverage = data.get("coverage", {})
        warnings = coverage.get("warnings", [])
        retryable = any(
            t.get("kind") == "extract"
            and t.get("status") == "failed"
            and (t.get("error") or "").startswith("Transient provider failure:")
            for t in tasks
        )
        if not busy and data.get("diagnostics"):
            with st.expander("Task diagnostics", expanded=True):
                for issue in data["diagnostics"]:
                    st.text(f"{issue['task_id']} · {issue['code']} · {issue['message']}")
        incomplete = not busy and coverage.get("complete") is False
        if incomplete:
            st.warning(
                "Document coverage is incomplete. Findings may omit claims from the sources below. "
                "Report export is blocked until coverage is complete."
            )
            if warnings:
                with st.expander("Sources needing attention", expanded=True):
                    for warning in warnings:
                        document = warning.get("document") or "Unknown document"
                        ref = warning.get("ref") or "Whole document or chunk"
                        code = warning.get("code", "unknown")
                        explanation = {
                            "extraction_failed": "Extraction failed",
                            "invalid_source_quote": "A source quote could not be verified",
                        }.get(code, "Extraction needs attention")
                        st.text(f"{document} · {ref} · {explanation}")
            if retryable:
                st.caption("A temporary provider failure may be recoverable by resuming the run.")
            else:
                st.caption(
                    "Inspect agent activity and the source text. If coverage remains incomplete, "
                    "start a new analysis after correcting the input or provider issue."
                )
        if (
            not busy
            and (state not in {"review", "complete"} or (incomplete and retryable))
            and st.button("Resume analysis", help="Continue using the original settings.")
        ):
            launch(work, config)
            st.rerun()
        st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
        st.subheader("Findings")
        if not findings:
            st.caption("Findings will appear here when analysis produces evidence.")
        else:
            selection = st.radio(
                "Show findings",
                ["All", "Pending", "Approved", "Rejected", "Flagged"],
                horizontal=True,
            )
            filtered = [
                f
                for f in findings
                if selection == "All"
                or (selection == "Flagged" and f.get("flagged"))
                or f.get("decision", "pending") == selection.lower()
            ]
            if not filtered:
                st.caption("No findings match this filter.")
            else:
                by_id = {f["id"]: f for f in filtered}

                def finding_name(fid):
                    f = by_id[fid]
                    topic = (
                        f.get("left", {}).get("topic")
                        or f.get("right", {}).get("topic")
                        or "Finding"
                    )
                    return f"{topic} · {f.get('label', 'Finding').title()}"

                fid = st.selectbox(
                    "Finding", list(by_id), format_func=finding_name, key=f"finding-{selection}"
                )
                finding = by_id[fid]
                decision = finding.get("decision", "pending")
                flag = " · flagged for review" if finding.get("flagged") else ""
                st.markdown(
                    f"**{finding.get('label', 'Finding').title()}** · {decision.title()}{flag}"
                )
                st.write(finding.get("reason", ""))
                from html import escape

                for col, side, source in zip(st.columns(2), ("left", "right"), ("A", "B")):
                    claim = finding.get(side, {})
                    doc = escape(str(claim.get("doc", "")))
                    ref = escape(str(claim.get("ref", "")))
                    quote = escape(str(claim.get("quote", "")))
                    col.markdown(
                        f'<div class="evidence"><div class="evidence-label">Source {source}</div>'
                        f'<div class="evidence-doc">{doc}</div><div class="evidence-ref">{ref}</div>'
                        f"<blockquote>{quote}</blockquote></div>",
                        unsafe_allow_html=True,
                    )
                st.caption(
                    "Evidence verified" if finding.get("verified") else "Evidence not verified"
                )
                a, b, c = st.columns(3)
                for col, label, value in [
                    (a, "Approve", "approved"),
                    (b, "Reject", "rejected"),
                    (c, "Request review", "review"),
                ]:
                    disabled = (
                        busy
                        or state not in {"review", "complete"}
                        or (value == "approved" and coverage.get("complete") is not True)
                        or decision == value
                        or (not finding.get("verified") and value != "rejected")
                        or (value == "review" and bool(finding.get("flagged")))
                    )
                    if col.button(
                        label,
                        key=f"{fid}-{value}",
                        disabled=disabled,
                        type="primary" if value == "approved" else "secondary",
                    ):
                        try:
                            runtime.decide(str(work), fid, value)
                            st.rerun()
                        except (ValueError, OSError, RuntimeError) as exc:
                            st.error(str(exc))
        st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
        st.subheader("Report")
        if busy:
            st.caption("Report becomes available when analysis finishes.")
        else:
            try:
                report = runtime.report(str(work))
            except (ValueError, OSError, RuntimeError) as exc:
                st.caption(f"Report unavailable: {exc}")
            else:
                st.download_button(
                    "Download report (JSON)",
                    json.dumps(report, indent=2, ensure_ascii=False),
                    file_name=f"claimscope-{work.name}.json",
                    mime="application/json",
                )

        st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
        with st.expander("Run details"):
            st.caption(f"{config['mode']} · {config['provider']} · Run {work.name}")
            routed = (runtime.status(str(work)).get("config") or {}).get("routed")
            if routed:
                st.caption(f"Chosen automatically: {routed}")
            st.write(
                f"Elapsed {metrics.get('elapsed_seconds', 0):.1f} s · "
                f"Dependency bound {metrics.get('critical_path_seconds', 0):.1f} s"
            )
            st.caption("The dependency bound excludes queueing and serialized execution.")
            st.write(f"Observed tokens {metrics.get('observed_tokens', 0):,}")
            st.caption(
                f"Input {metrics.get('input_tokens', 0):,} · "
                f"Output {metrics.get('output_tokens', 0):,} · "
                f"Estimated charges {metrics.get('estimated_tokens', 0):,} · "
                f"Reservations {metrics.get('reserved_tokens', 0):,}"
            )
            if metrics:
                st.json(metrics)
        if tasks:
            with st.expander("Agent activity"):
                st.dataframe(tasks, hide_index=True)

    workspace()
