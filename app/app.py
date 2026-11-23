"""FixFair: Tucson home repair marketplace. MIS 552 Platform Project, Group 1.

Entry point. Run from the repo root:
    streamlit run app/app.py
Cached demo mode needs no API key. Live mode reads OPENAI_API_KEY from the environment.

Pages live in app/app_pages/ (one per feature, in demo order). Shared UI pieces live in
app/ui/components.py; cached stand-ins for unfinished features live in app/ui/demo_runs.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

from app.shared.memory import homeowners
from app.ui.components import STEPS, all_jobs, load_all, memory_panel

st.set_page_config(page_title="FixFair", page_icon=":material/home_repair_service:", layout="wide")

# ---- session state, initialised once, shared by every page ---------------------------------
jobs, pros, past = load_all()
st.session_state.setdefault("job_id", jobs[0].job_id)
st.session_state.setdefault("visited", set())
st.session_state.setdefault("plan_status", {})      # job_id -> "pending" | "approved" | "rejected"
st.session_state.setdefault("traces", {})           # job_id -> list[TraceStep]
st.session_state.setdefault("holds", [])            # mock slot holds (never real)
st.session_state.setdefault("deals", {})            # job_id -> negotiation result
st.session_state.setdefault("deposits", [])         # mock deposits, only after a person approves
st.session_state.setdefault("custom_cards", {})     # job_id -> SnapCard scoped by the user on Snap & scope
st.session_state.setdefault("homeowner_id", "HO1")   # whose memory every page reads (app/shared/memory.py)

LIVE = bool(os.environ.get("OPENAI_API_KEY"))

# ---- navigation: top bar, in the order of the demo -----------------------------------------
home = st.Page("app_pages/home.py", title="Start here", icon=":material/home:", default=True)
pages = [home] + [st.Page(f, title=f"{t}", icon=ic) for f, t, ch, ic in STEPS]
nav = st.navigation(pages, position="top")
for (f, *_), pg in zip(STEPS, pages[1:]):     # mark the page being opened now, so the sidebar is current
    if nav.url_path == pg.url_path:
        st.session_state.visited.add(f)

# ---- sidebar: app identity, mode, and the one global choice (which job we are following) ---
with st.sidebar:
    st.markdown("## :material/home_repair_service: FixFair")
    st.caption("Tucson home repair, scoped and priced fairly")
    if LIVE:
        st.badge("Live mode: key found in environment", icon=":material/bolt:", color="orange")
    else:
        st.badge("Cached demo mode: no API key", icon=":material/cloud_off:", color="gray")

    followable = all_jobs()
    st.selectbox(
        "Job we are following",
        [j.job_id for j in followable],
        key="job_id",
        format_func=lambda jid: next(f"{j.job_id} · {j.issue}" for j in followable if j.job_id == jid),
        help="Every page works on this job, so you can watch one request travel through all five features.",
    )

    people = homeowners()
    st.selectbox("Homeowner", [h["homeowner_id"] for h in people], key="homeowner_id",
                 format_func=lambda hid: next(h["label"] for h in people if h["homeowner_id"] == hid),
                 help="Switch to the new homeowner to see every page without memory.")
    memory_panel()

    st.markdown("**Demo path**")
    visited = st.session_state.visited
    for f, t, ch, ic in STEPS:
        done = f in visited
        st.page_link(f, label=f"{ch}  {t}", icon=":material/check_circle:" if done else ic)
    st.progress(len([s for s in STEPS if s[0] in visited]) / len(STEPS),
                text=f"{len([s for s in STEPS if s[0] in visited])} of {len(STEPS)} steps visited")

    st.caption("MIS 552 Group 1: Dami, Sruti, Reid, Sharaan. Synthetic data and mock tools only.")

nav.run()
