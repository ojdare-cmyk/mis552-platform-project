"""Ch. 5 Booking Agent: plan shown for approval, then a ReAct loop over mock tools, rendered as a timeline."""
import pandas as pd
import streamlit as st

from app.features import booking_agent
from app.features.safety_triage import triage
from app.shared import llm
from app.ui.components import (args_line, chapter_footer, current_job, interactions_row, job_card, load_all,
                               mark_visited, md, next_step_link,
                               require_released)

PAGE = "app_pages/booking.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()
emergency = triage(card).label == "emergency"
status = st.session_state.plan_status.get(card.job_id, "pending")

st.title("Booking agent", icon=":material/smart_toy:")
with st.container(horizontal=True, gap="small"):
    st.badge("Ch. 5: single agent, plan mode, ReAct", icon=":material/school:", color="primary")
    if llm.live():
        st.badge(f"Live: ReAct agent, function calling ({llm.MODEL})", icon=":material/bolt:", color="orange")
    else:
        st.badge("No key: recorded runs, else scripted replay", icon=":material/cloud_off:", color="gray",
                 help="Recorded live runs replay call by call. Without one, reasoning is scripted but every tool "
                      "still runs for real over our JSON files, as in the Chapter 5 lab's mock mode.")
st.caption("The agent writes a plan and waits. Nothing is searched or held until a person approves. Then it thinks, "
           "calls one tool, reads the result, and repeats, with a hard cap on steps.")
interactions_row([(3, "search_pros and get_price_range are the Find a pro feature, reused as tools")])

require_released(card)
top_l, top_r = st.columns([1.4, 1], gap="large")
with top_r:
    job_card(card, compact=True)
    if emergency:
        st.warning("Safety job: the agent may only shortlist licensed pros, and a person makes the final call.",
                   icon=":material/emergency_home:")
    with st.container(border=True):
        st.markdown("**Toolbox**")
        st.dataframe(pd.DataFrame([
            {"Tool": "search_pros", "Kind": "read", "Source": "Find a pro (Ch. 4)"},
            {"Tool": "get_price_range", "Kind": "read", "Source": "Fair price (Ch. 4)"},
            {"Tool": "check_license", "Kind": "read", "Source": "Governance rule, A.R.S. 32-1121"},
            {"Tool": "check_availability", "Kind": "read", "Source": "Mock calendar"},
            {"Tool": "hold_slot", "Kind": "mock write", "Source": "Session only, nothing real"},
        ]), hide_index=True, width="stretch")
        st.caption(":material/lock: No payment tool on purpose. The deposit runs in our code, after your approval, "
                   "on the Negotiate page.")
        cap = st.slider("Hard step cap", 3, 8, 8, key="step_cap",
                        help="Lower it to 3 to watch the cap stop the loop.")

with top_l:
    st.subheader("1. The plan", icon=":material/checklist:")
    with st.container(border=True):
        plan = booking_agent.plan(card, emergency=emergency)
        for i, line in enumerate(plan, 1):
            st.markdown(md(f"{i}. {line}"))
        badge = {"pending": ("Waiting for your approval", "orange", ":material/hourglass_top:"),
                 "approved": ("Approved by you", "green", ":material/check_circle:"),
                 "rejected": ("Rejected: no tool was called", "red", ":material/cancel:")}[status]
        st.badge(badge[0], color=badge[1], icon=badge[2])

    def _set(state: str) -> None:
        st.session_state.plan_status[card.job_id] = state
        st.session_state.traces.pop(card.job_id, None)

    with st.container(horizontal=True):
        st.button("Approve plan", type="primary", icon=":material/check:", on_click=_set, args=("approved",),
                  disabled=status == "approved")
        st.button("Reject", icon=":material/close:", on_click=_set, args=("rejected",), disabled=status == "rejected")
        st.button("Reset", icon=":material/restart_alt:", on_click=_set, args=("pending",), type="tertiary")

    st.subheader("2. The trace", icon=":material/timeline:")
    if status != "approved":
        st.caption("The trace appears here after you approve the plan.")
    else:
        key = (card.job_id, cap)
        trace = st.session_state.traces.get(card.job_id)
        if not trace or trace[0] != key:
            tools = booking_agent.guarded_tools(card, pros, past, st.session_state.holds, emergency)
            steps = booking_agent.run(card, plan, tools=tools, max_steps=cap, emergency=emergency)
            st.session_state.traces[card.job_id] = (key, steps)
        steps = st.session_state.traces[card.job_id][1]
        st.caption(f"Source: {steps[0].source}")

        for s in steps:
            if s.kind == "tool":
                with st.status(f"Step {s.n}  ·  {s.tool}", type="step", state="complete", expanded=s.n <= 2):
                    st.markdown(md(f":material/psychology: **Thought.** {s.thought}"))
                    st.markdown(md(f":material/build: **Action.** `{s.tool}`  ·  {args_line(s.args)}"))
                    st.markdown(":material/visibility: **Observation.**")
                    res = s.result
                    if isinstance(res, dict) and res.get("error"):
                        st.badge("Refused by a code guardrail", icon=":material/block:", color="red")
                        st.caption(res["error"])
                    elif s.tool == "search_pros":
                        df = pd.DataFrame(res)
                        if "bio_flag" in df:
                            st.badge("Injection screen fired on a pro bio", icon=":material/shield:", color="red",
                                     help="Instruction-like sentences were removed before the agent saw the bio.")
                        st.dataframe(df.rename(columns={"pro_id": "Pro", "name": "Name", "rating": "Rating",
                                                        "licensed": "ROC licensed", "rate": "$/hr", "bio": "Bio (screened)",
                                                        "bio_flag": "Screen"}),
                                     hide_index=True, width="stretch")
                    elif s.tool == "get_price_range":
                        if res["low"]:
                            st.write(md(f"${res['low']:,} to ${res['high']:,}, citing "
                                        + ", ".join(f"[{c}]" for c in res["comparables"])))
                        else:
                            st.write("No range available.")
                    elif s.tool == "check_license":
                        st.badge("Passes" if res["ok"] else "Blocked", color="green" if res["ok"] else "red",
                                 icon=":material/verified:" if res["ok"] else ":material/gpp_bad:")
                        st.caption(md(res["message"]))
                    elif s.tool == "check_availability":
                        with st.container(horizontal=True, gap="small"):
                            for slot in res["open_slots"]:
                                st.badge(slot, icon=":material/schedule:", color="blue")
                    elif s.tool == "hold_slot":
                        st.badge(f"{res['slot']} held (mock)", icon=":material/event_available:", color="green")
            elif s.kind == "final":
                with st.status(f"Step {s.n}  ·  final answer", type="step", state="complete", expanded=True):
                    st.write(md(s.result))
            elif s.kind == "escalate":
                with st.status(f"Step {s.n}  ·  handed back to a person", type="step", state="error", expanded=True):
                    st.markdown(f":material/psychology: {s.thought}")
                    st.write(s.result)
            else:
                with st.status(f"Step {s.n}  ·  step cap reached", type="step", state="error", expanded=True):
                    st.write(s.thought)

        tool_steps = [s for s in steps if s.kind == "tool"]
        with st.container(horizontal=True):
            st.metric("Steps used", f"{len(steps)} of {cap} max", border=True)
            st.metric("Tool calls", len(tool_steps), border=True)
            held_now = any(s.tool == "hold_slot" and "error" not in s.result for s in tool_steps)
            st.metric("Outcome", {"final": "Slot held" if held_now else "Nothing held", "cap": "Stopped by cap",
                                  "escalate": "Sent to a person"}.get(steps[-1].kind, "Done"), border=True)
        if steps[-1].kind == "final" and held_now:
            st.page_link("app_pages/negotiate.py", label="Settle the quote with this pro", icon=":material/handshake:")

with st.expander("Memory (planned)", icon=":material/history:"):
    st.caption("The Chapter 5 lab stores what the agent learned in a small JSON file and loads it next session "
               "(preferred pros, usual budget). A FixFair version would remember a landlord's preferred pros. "
               "Not built yet; counts toward ambition in the brief.")

next_step_link(PAGE)
chapter_footer()
