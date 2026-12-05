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

from app.shared import auth, budget
from app.shared.memory import homeowners, state_dir
from app.ui.components import ANNOTATIONS_KEY, STEPS, all_jobs, annotations_on, label, load_all, memory_panel

UI = Path(__file__).resolve().parent / "ui"
st.set_page_config(page_title="FixFair", page_icon=str(UI / "logo_icon.svg"), layout="wide")
st.logo(str(UI / "logo.svg"), icon_image=str(UI / "logo_icon.svg"), size="large")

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
st.session_state.setdefault(ANNOTATIONS_KEY, True)    # course annotations on by default (grading view)

# ---- who is using FixFair (app/shared/auth.py). The homeowner id decides whose memory, hold requests and audit
# rows every page reads. In guest and login mode it comes only from the session or the identity token, never from
# a widget the visitor controls.
AUTH = auth.mode()
if AUTH == "login":
    if not auth.login_configured():
        st.error("Login mode needs Authlib and an [auth] section in .streamlit/secrets.toml "
                 "(see .streamlit/secrets.example.toml). Or run with FIXFAIR_AUTH=demo locally.", icon=":material/lock:")
        st.stop()
    if not st.user.is_logged_in:
        st.title("FixFair", icon=":material/home_repair_service:")
        st.write("Tucson home repair, scoped and priced fairly. Sign in to see your jobs, memory and hold requests.")
        st.button("Sign in", type="primary", icon=":material/login:", on_click=st.login)
        st.stop()
    st.session_state["homeowner_id"] = auth.id_for_subject(str(st.user.get("sub") or st.user.get("email")))
elif AUTH == "guest":
    if not str(st.session_state.get("homeowner_id", "")).startswith("g_"):
        st.session_state["homeowner_id"] = auth.new_guest_id()

        @st.cache_resource(ttl=3600)
        def _prune() -> int:
            return auth.prune_guests(state_dir())
        _prune()
else:
    st.session_state.setdefault("homeowner_id", "HO1")

# whose spending this page run counts against (app/shared/budget.py)
if AUTH == "login":
    budget.set_client(st.session_state["homeowner_id"])
else:
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    ctx = get_script_run_ctx()
    budget.set_client(f"session:{ctx.session_id if ctx else 'none'}")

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
    st.caption("Tucson home repair, scoped and priced fairly")
    if LIVE:
        spend = budget.status()
        if not spend["ok"] or spend["left"] <= 0 or spend["mine"] >= spend["client_cap"]:
            st.badge("Budget reached: recorded and offline only", icon=":material/money_off:", color="red")
        else:
            st.badge("Live mode: key found in environment", icon=":material/bolt:", color="orange")
    else:
        st.badge("Cached demo mode: no API key", icon=":material/cloud_off:", color="gray")
    st.toggle("Course annotations", key=ANNOTATIONS_KEY, help="On: chapter and interaction badges and technical "
              "notes for grading. Off: the same app as a homeowner would see it. Safeguards show either way.")

    followable = all_jobs()
    st.selectbox(
        "Job we are following",
        [j.job_id for j in followable],
        key="job_id",
        format_func=lambda jid: next(f"{j.job_id} · {j.issue}" for j in followable if j.job_id == jid),
        help="Every page works on this job, so you can watch one request travel through all five features.",
    )

    if AUTH == "demo":
        people = homeowners()
        st.selectbox("Homeowner", [h["homeowner_id"] for h in people], key="homeowner_id",
                     format_func=lambda hid: next(h["label"] for h in people if h["homeowner_id"] == hid),
                     help="Switch to the new homeowner to see every page without memory. Demo mode only: a public "
                          "deployment runs in guest or login mode, where nobody can switch to someone else.")
    elif AUTH == "guest":
        st.badge("Private guest session", icon=":material/shield_person:", color="green",
                 help="Your memory and hold requests are yours alone and are deleted after a day. Nobody else who "
                      "opens this link can see them.")
    else:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption(f":material/account_circle: {st.user.get('name') or st.user.get('email')}")
            st.button("Log out", icon=":material/logout:", on_click=st.logout, type="tertiary")
    memory_panel()

    st.markdown(label("**Demo path**", "**Your repair, step by step**"))
    visited = st.session_state.visited
    for f, t, ch, ic in STEPS:
        done = f in visited
        st.page_link(f, label=label(f"{ch}  {t}", t), icon=":material/check_circle:" if done else ic)
    st.progress(len([s for s in STEPS if s[0] in visited]) / len(STEPS),
                text=f"{len([s for s in STEPS if s[0] in visited])} of {len(STEPS)} steps visited")

    if annotations_on():
        st.caption("MIS 552 Group 1: Dami, Sruti, Reid, Sharaan. Synthetic data and mock tools only.")

nav.run()
