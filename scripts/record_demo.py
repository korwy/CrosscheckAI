"""Record a CrosscheckAI demo video with Playwright, then compose it with ffmpeg.

Start the app first, then run the three steps:
  uv run --no-project --with playwright python scripts/record_demo.py run URL OUT FILE...
  uv run --no-project --with playwright python scripts/record_demo.py review URL OUT PLAN.json
  python3 scripts/record_demo.py compose OUT
Or record one continuous session with no captions, then compose it:
  ... record_demo.py full URL OUT FILE...   (write OUT/plan.json when it pauses)
  python3 scripts/record_demo.py compose-full OUT
Set CAPTIONS=0 to record without captions and SPEED to change the fast-forward factor.
CLAIMSCOPE_HOME must match the app's run folder (default .claimscope/runs).
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

VIEW = {"width": 1440, "height": 900}
CAPTIONS = os.environ.get("CAPTIONS", "1") != "0"
SPEED = int(os.environ.get("SPEED", "8"))
RUNS = Path(os.environ.get("CLAIMSCOPE_HOME", ".claimscope/runs")).resolve()
CAPTION_JS = """(text) => {
  let el = document.getElementById('demo-caption');
  if (!text) { if (el) el.remove(); return; }
  if (!el) {
    el = document.createElement('div');
    el.id = 'demo-caption';
    el.style.cssText = 'position:fixed;right:32px;top:24px;z-index:99999;max-width:760px;'
      + 'background:#121212;color:#fff;padding:14px 20px;border-left:4px solid #FF4F1F;'
      + 'font:600 22px/1.35 Inter,-apple-system,Helvetica,Arial,sans-serif;';
    document.body.appendChild(el);
  }
  el.textContent = text;
}"""


def caption(page, text):
    if CAPTIONS:
        page.evaluate(CAPTION_JS, text)


def start(playwright, out, name):
    browser = playwright.chromium.launch(
        headless=True, executable_path=os.environ.get("CHROME_EXECUTABLE")
    )
    context = browser.new_context(
        viewport=VIEW, record_video_dir=str(out / f"tmp-{name}"), record_video_size=VIEW
    )
    page = context.new_page()
    return browser, context, page


def stop(browser, context, page, out, name):
    video = page.video
    context.close()
    target = out / f"{name}.webm"
    shutil.move(video.path(), target)
    shutil.rmtree(out / f"tmp-{name}", ignore_errors=True)
    browser.close()
    return target


def choose(page, label, text, nth=0):
    box = page.get_by_role("combobox", name=label, exact=True)
    box.click()
    page.keyboard.type(text, delay=30)
    page.get_by_role("option").filter(has_text=text).nth(nth).click()
    page.wait_for_timeout(1200)


def run(url, out, files):
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in RUNS.iterdir()} if RUNS.is_dir() else set()
    with sync_playwright() as playwright:
        browser, context, page = start(playwright, out, "a")
        t0 = time.monotonic()
        page.goto(url)
        page.get_by_role("heading", name="Compare documents").wait_for(timeout=60000)
        page.wait_for_load_state("networkidle")
        caption(page, "Two real documents: Google's 2023 and 2024 environmental reports")
        page.wait_for_timeout(3000)
        page.locator('input[type="file"]').set_input_files(files)
        page.wait_for_function(
            "[...document.querySelectorAll('button')].some("
            "b => b.innerText.includes('Start analysis') && !b.disabled)",
            timeout=60000,
        )
        page.wait_for_timeout(2000)
        button = page.get_by_role("button", name="Start analysis")
        caption(page, "One click starts the parallel agents")
        page.wait_for_timeout(2000)
        button.click()
        clicked = time.monotonic() - t0
        agents = page.get_by_role("heading", name="Agents", exact=True)
        agents.wait_for(timeout=120000)
        agents.scroll_into_view_if_needed()
        caption(page, f"Extraction agents read both reports at the same time  ·  {SPEED}x speed")
        page.get_by_text("candidate pairs").first.wait_for(timeout=900000)
        caption(
            page,
            "Comparison agents label each claim pair, verification agents check them "
            f"independently  ·  {SPEED}x speed",
        )
        summary = page.get_by_text("faster in parallel")
        summary.wait_for(timeout=900000)
        done = time.monotonic() - t0
        agents.scroll_into_view_if_needed()
        caption(page, "Finished: every agent's result, and the speed-up from running in parallel")
        page.wait_for_timeout(6000)
        end = time.monotonic() - t0
        stop(browser, context, page, out, "a")
    after = sorted(
        (p for p in RUNS.iterdir() if p.name not in before), key=lambda p: p.stat().st_mtime
    )
    timing = {"clicked": clicked, "done": done, "end": end, "run": after[-1].name if after else ""}
    (out / "timing-a.json").write_text(json.dumps(timing, indent=2))
    print(json.dumps(timing))


def review(url, out, plan_path):
    from playwright.sync_api import sync_playwright

    plan = json.loads(Path(plan_path).read_text())
    with sync_playwright() as playwright:
        browser, context, page = start(playwright, out, "b")
        page.goto(url)
        page.get_by_role("heading", name="Compare documents").wait_for(timeout=60000)
        page.wait_for_load_state("networkidle")
        page.get_by_text("Saved runs", exact=True).scroll_into_view_if_needed()
        choose(page, "Select a saved run", plan["run"][:6])
        page.get_by_role("button", name="Open run").click()
        page.get_by_role("heading", name="Evidence review").wait_for(timeout=60000)
        page.get_by_role("heading", name="Agents", exact=True).scroll_into_view_if_needed()
        page.wait_for_timeout(1500)
        for step in plan["agents"]:
            caption(page, step["caption"])
            choose(page, "Inspect an agent's output", step["search"], step.get("nth", 0))
            page.locator("ul.agent-output").scroll_into_view_if_needed()
            page.wait_for_timeout(step.get("hold", 7000))
        page.get_by_role("heading", name="Findings", exact=True).scroll_into_view_if_needed()
        page.wait_for_timeout(1500)
        for step in plan["findings"]:
            caption(page, step["caption"])
            choose(page, "Finding", step["search"], step.get("nth", 0))
            page.locator(".evidence").first.scroll_into_view_if_needed()
            page.mouse.wheel(0, 120)
            page.wait_for_timeout(step.get("hold", 8000))
            if step.get("decision"):
                try:
                    page.get_by_role("button", name=step["decision"], exact=True).click()
                except Exception:
                    page.screenshot(path=str(out / "fail.png"), full_page=True)
                    raise
                page.wait_for_timeout(2500)
        caption(page, plan.get("closing", "You decide: approve, reject or flag each finding"))
        page.wait_for_timeout(4000)
        stop(browser, context, page, out, "b")


def show(page, plan):
    """Walk through agent outputs and findings on the open results page, without captions."""
    page.get_by_role("heading", name="Agents", exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(1500)
    for step in plan["agents"]:
        choose(page, "Inspect an agent's output", step["search"], step.get("nth", 0))
        page.locator("ul.agent-output").scroll_into_view_if_needed()
        page.wait_for_timeout(step.get("hold", 7000))
    page.get_by_role("heading", name="Findings", exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(1500)
    for step in plan["findings"]:
        choose(page, "Finding", step["search"], step.get("nth", 0))
        page.locator(".evidence").first.scroll_into_view_if_needed()
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(step.get("hold", 8000))
        if step.get("decision"):
            page.get_by_role("button", name=step["decision"], exact=True).click()
            page.wait_for_timeout(2500)
    page.wait_for_timeout(3000)


def full(url, out, files):
    """Record one continuous session; pause after the analysis until OUT/plan.json exists."""
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    plan_path = out / "plan.json"
    plan_path.unlink(missing_ok=True)
    before = {p.name for p in RUNS.iterdir()} if RUNS.is_dir() else set()
    with sync_playwright() as playwright:
        browser, context, page = start(playwright, out, "full")
        t0 = time.monotonic()
        page.goto(url)
        page.get_by_role("heading", name="Compare documents").wait_for(timeout=60000)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2500)
        page.locator('input[type="file"]').set_input_files(files)
        page.wait_for_function(
            "[...document.querySelectorAll('button')].some("
            "b => b.innerText.includes('Start analysis') && !b.disabled)",
            timeout=60000,
        )
        page.wait_for_timeout(2500)
        page.get_by_role("button", name="Start analysis").click()
        clicked = time.monotonic() - t0
        agents = page.get_by_role("heading", name="Agents", exact=True)
        agents.wait_for(timeout=120000)
        agents.scroll_into_view_if_needed()
        page.get_by_text("faster in parallel").wait_for(timeout=900000)
        done = time.monotonic() - t0
        agents.scroll_into_view_if_needed()
        page.wait_for_timeout(6000)
        pause_start = time.monotonic() - t0
        after = sorted(
            (p for p in RUNS.iterdir() if p.name not in before), key=lambda p: p.stat().st_mtime
        )
        run_id = after[-1].name if after else ""
        (out / "waiting.json").write_text(json.dumps({"run": run_id}))
        print(f"Waiting for {plan_path} (run {run_id})", flush=True)
        while not plan_path.exists():
            page.wait_for_timeout(2000)
        pause_end = time.monotonic() - t0
        show(page, json.loads(plan_path.read_text()))
        end = time.monotonic() - t0
        stop(browser, context, page, out, "full")
    timing = {
        "clicked": clicked,
        "done": done,
        "pause_start": pause_start,
        "pause_end": pause_end,
        "end": end,
        "run": run_id,
    }
    (out / "timing-full.json").write_text(json.dumps(timing, indent=2))
    print(json.dumps(timing))


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def compose(out):
    t = json.loads((out / "timing-a.json").read_text())
    parts = out / "parts"
    parts.mkdir(exist_ok=True)
    enc = ["-vf", "scale=1440:900,fps=30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an"]
    a, b = str(out / "a.webm"), str(out / "b.webm")
    ffmpeg("-i", a, "-t", f"{t['clicked'] + 1:.2f}", *enc, str(parts / "1.mp4"))
    fast = f"setpts=PTS/{SPEED},scale=1440:900,fps=30"
    ffmpeg(
        "-ss", f"{t['clicked'] + 1:.2f}", "-to", f"{t['done']:.2f}", "-i", a,
        "-vf", fast, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(parts / "2.mp4"),
    )
    ffmpeg("-ss", f"{t['done']:.2f}", "-i", a, *enc, str(parts / "3.mp4"))
    ffmpeg("-i", b, *enc, str(parts / "4.mp4"))
    listing = parts / "list.txt"
    listing.write_text("".join(f"file '{n}.mp4'\n" for n in range(1, 5)))
    target = out / "crosscheckai-demo.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(target))
    print(target)


def compose_full(out):
    t = json.loads((out / "timing-full.json").read_text())
    parts = out / "parts"
    parts.mkdir(exist_ok=True)
    src = str(out / "full.webm")
    enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-an"]
    normal = ["-vf", "scale=1440:900,fps=30", *enc]
    fast = ["-vf", f"setpts=PTS/{SPEED},scale=1440:900,fps=30", *enc]
    cuts = [
        (0, t["clicked"] + 1, normal),
        (t["clicked"] + 1, t["done"], fast),
        (t["done"], t["pause_start"], normal),
        (t["pause_end"], t["end"] + 1, normal),
    ]
    for n, (a, b, args) in enumerate(cuts, 1):
        ffmpeg("-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", src, *args, str(parts / f"{n}.mp4"))
    listing = parts / "list.txt"
    listing.write_text("".join(f"file '{n}.mp4'\n" for n in range(1, len(cuts) + 1)))
    target = out / "crosscheckai-demo.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(target))
    print(target)


def main():
    command, args = sys.argv[1], sys.argv[2:]
    if command == "run":
        run(args[0], Path(args[1]), args[2:])
    elif command == "review":
        review(args[0], Path(args[1]), args[2])
    elif command == "compose":
        compose(Path(args[0]))
    elif command == "full":
        full(args[0], Path(args[1]), args[2:])
    elif command == "compose-full":
        compose_full(Path(args[0]))
    else:
        raise SystemExit("Usage: record_demo.py run|review|compose ...")


if __name__ == "__main__":
    main()
