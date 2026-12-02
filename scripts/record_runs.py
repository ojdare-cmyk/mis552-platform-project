"""Record live model runs into cache/ so the graded cached demo replays real model output (brief: "the recorded runs
for cached demo mode").

    export OPENAI_API_KEY=...                      # your key; never commit it
    python scripts/record_runs.py                  # about 10-20 minutes and roughly $1-2 at gpt-4o-mini prices
    python scripts/record_runs.py --check          # afterwards, with no key: how much of the demo now replays

Then commit cache/ (the recordings) and tests/results/ (the live eval scores). Re-record whenever a prompt changes: a
recording replays only for a byte-identical request.

What it records, by opening the real pages the way a grader clicks through them (Streamlit's AppTest, in this process):
- each sample job J01-J06 through Safety check, Find a pro, Booking (plan approved), Negotiate and Trust & governance;
  both orders (booking first, and Negotiate first), because a held slot changes what the negotiators are told;
- Snap & scope with the default test photo, and the Outside agents demo assistant;
- the Snap & Scope and triage evals on the gold set (live scores for the report).
Each pass starts from a fresh state folder, so memory is the demo homeowner's starting memory, as on a fresh install.
It runs once per embedding backend: TF-IDF (what a grader without the bge model cached gets) and bge (your laptop),
because search results feed the booking agent's prompt.

The spend cap still applies. This raises it for the run only (default $5 a day, $3 a client); --daily and --client
change that. Past the cap, pages fall back and the summary says how many calls were refused.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "app.py")
JOBS = ["J01", "J02", "J03", "J04", "J05", "J06"]
PAGES = ["safety", "find_pro", "booking", "negotiate", "governance"]


# ---- driving the pages ----------------------------------------------------------------------------
def _new_session(timeout: int):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=timeout)
    at.run()
    return at


def _click(at, label: str) -> bool:
    btn = next((b for b in at.button if b.label.startswith(label) and not b.disabled), None)
    if btn is None:
        return False
    btn.click().run()
    return True


def _visit(at, page: str, problems: list, tag: str) -> None:
    at.switch_page(f"app_pages/{page}.py").run()
    if _click(at, "I reviewed this card"):            # a card the live judge held back: record the released page too
        problems.append(f"{tag} {page}: the safety judge held the card back; released it to record the rest")
    if page == "booking":
        _click(at, "Approve plan")
    if page == "outside_agents":
        _click(at, "Run the assistant")
    for e in at.exception:
        problems.append(f"{tag} {page}: {e.value[:160]}")


def _fresh_state() -> None:
    """A new, empty state folder: the demo homeowner's seed memory and an empty spend ledger for this pass."""
    os.environ["FIXFAIR_STATE_DIR"] = tempfile.mkdtemp(prefix="fixfair_record_")


def drive(timeout: int) -> list[str]:
    """Every page a grader is likely to open, in both orders. Returns problems seen."""
    problems: list[str] = []
    for job in JOBS:
        for order in (PAGES, ["negotiate", "safety", "find_pro", "booking", "negotiate"]):
            _fresh_state()
            at = _new_session(timeout)
            at.session_state["job_id"] = job
            for page in order:
                _visit(at, page, problems, job)
    _fresh_state()
    at = _new_session(timeout)
    at.session_state["snap_mode"] = "My own photo and sentence"
    at.session_state["snap_photo_src"] = "A test photo"
    _visit(at, "snap_scope", problems, "snap")
    _visit(at, "outside_agents", problems, "mcp")
    return problems


# ---- one backend, in its own process --------------------------------------------------------------
def _worker(timeout: int, evals: bool) -> None:
    sys.path.insert(0, str(ROOT))
    from app.features import find_pro
    from app.shared import budget, llm

    budget.set_client("record_runs")
    backend = find_pro.embed_backend()
    problems = drive(timeout)
    if evals:
        for cmd in (["tests/eval_snap_scope.py"], ["tests/eval_snap_scope.py", "--no-photo"],
                    ["tests/eval_triage.py"], ["tests/eval_triage.py", "--e2e"]):
            r = subprocess.run([sys.executable, *cmd], cwd=ROOT, capture_output=True, text=True)
            if r.returncode:
                problems.append(f"{' '.join(cmd)} failed: {r.stderr[-200:]}")
    live = [c for c in llm.COST_LOG if c["source"] == "live"]
    print(json.dumps({"backend": backend, "live_calls": len(live), "usd": round(sum(c["usd"] for c in live), 4),
                      "problems": problems}))


def _run_backend(embed: str, timeout: int, evals: bool, check: bool) -> dict:
    env = {**os.environ, "FIXFAIR_EMBED": embed}
    if embed == "auto":
        env["HF_HUB_OFFLINE"] = "1"
    flag = "--_check" if check else "--_worker"
    r = subprocess.run([sys.executable, __file__, flag, "--timeout", str(timeout)] + (["--_evals"] if evals else []),
                       cwd=ROOT, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or ["{}"])[-1]
    try:
        return json.loads(last)
    except json.JSONDecodeError:
        return {"backend": embed, "error": (r.stderr or r.stdout)[-600:]}


# ---- check: what replays with no key --------------------------------------------------------------
def measure_replay(timeout: int) -> dict:
    """With no key, drive the same pages and count model calls that found a recording and calls that missed."""
    os.environ.pop("OPENAI_API_KEY", None)
    from app.features import find_pro, snap_scope
    from app.shared import llm

    hits, misses = {}, {}
    real_call, real_scope = llm.call, snap_scope.scope

    def counting_call(feature, *a, **k):
        try:
            r = real_call(feature, *a, **k)
            hits[feature] = hits.get(feature, 0) + 1
            return r
        except llm.NoModel:
            misses[feature] = misses.get(feature, 0) + 1
            raise

    def counting_scope(*a, **k):
        card = real_scope(*a, **k)
        bucket = hits if card.source.startswith("cached") else misses
        bucket["snap_scope (vision)"] = bucket.get("snap_scope (vision)", 0) + 1
        return card

    llm.call, snap_scope.scope = counting_call, counting_scope
    try:
        problems = drive(timeout)
    finally:
        llm.call, snap_scope.scope = real_call, real_scope
    return {"backend": find_pro.embed_backend(), "hits": hits, "misses": misses, "problems": problems}


def _checker(timeout: int) -> None:
    sys.path.insert(0, str(ROOT))
    print(json.dumps(measure_replay(timeout)))


# ---- main ------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="no key: report how much of the demo replays")
    ap.add_argument("--backends", default="tfidf,auto", help="tfidf (graders), auto (bge if cached), or both")
    ap.add_argument("--no-evals", action="store_true", help="skip the gold-set evals")
    ap.add_argument("--daily", type=float, default=5.0, help="spend cap for the whole run, USD")
    ap.add_argument("--client", type=float, default=3.0, help="spend cap for this script as one client, USD")
    ap.add_argument("--timeout", type=int, default=240, help="seconds a page may take")
    ap.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--_check", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--_evals", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a._worker:
        _worker(a.timeout, a._evals)
        return 0
    if a._check:
        _checker(a.timeout)
        return 0

    if not a.check and not os.environ.get("OPENAI_API_KEY"):
        print("Set OPENAI_API_KEY in this terminal first (export OPENAI_API_KEY=...). Nothing was recorded.")
        return 2
    os.environ["FIXFAIR_DAILY_USD"], os.environ["FIXFAIR_CLIENT_USD"] = str(a.daily), str(a.client)
    os.environ.setdefault("FIXFAIR_AUTH", "demo")

    backends = [b.strip() for b in a.backends.split(",") if b.strip()]
    for i, embed in enumerate(backends):
        evals = not a.check and not a.no_evals and i == 0          # evals once: they don't depend on search
        print(f"{'Checking' if a.check else 'Recording'} with FIXFAIR_EMBED={embed} ...", flush=True)
        res = _run_backend(embed, a.timeout, evals, a.check)
        if "error" in res:
            print(f"  failed:\n{res['error']}")
            continue
        if a.check:
            hit, miss = sum(res["hits"].values()), sum(res["misses"].values())
            print(f"  backend {res['backend']}: {hit} model calls replayed, {miss} missed "
                  f"({hit / max(hit + miss, 1):.0%} replay)")
            for f in sorted(set(res["hits"]) | set(res["misses"])):
                print(f"    {f:<26} replayed {res['hits'].get(f, 0):>4}   missed {res['misses'].get(f, 0):>4}")
        else:
            print(f"  backend {res['backend']}: {res['live_calls']} live calls, ${res['usd']:.4f}")
        for p in res["problems"][:15]:
            print(f"    ! {p}")
    if not a.check:
        files = sorted(p.name for p in (ROOT / "cache").glob("*.json"))
        print(f"\ncache/ now holds: {', '.join(files) or 'nothing'}")
        print("Next: python scripts/record_runs.py --check   (no key), then commit cache/ and tests/results/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
