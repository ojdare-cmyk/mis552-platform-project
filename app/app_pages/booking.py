"""Ch. 5 Booking Agent: plan shown for approval, then a ReAct loop over mock tools, rendered as a timeline."""
import pandas as pd
import streamlit as st

from app.features import booking_agent
from app.features.safety_triage import triage
from app.shared import llm
from app.ui.components import (annotations_on, args_line, chapter_footer, clean, course_caption, current_job,
                               interactions_row, job_card, label, load_all, mark_visited, md, memory_store,
                               next_step_link, require_released, safe_md)

PAGE = "app_pages/booking.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()
emergency = triage(card).label == "emergency"
status = st.session_state.plan_status.get(card.job_id, "pending")

st.title("Booking agent", icon=":material/smart_toy:")
if annotations_on():                    # off: the sidebar badge already says which mode is running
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
interactions_row([(3, "search_pros and get_price_range are the Find a pro feature, reused as tools"),
                  (5, "the agent reads your memory; the hold is saved to it"),
                  (6, "the agent can suggest a memory; you confirm it")])
mem = memory_store()
profile = mem.profile()

require_released(card)
picked = next((p for p in pros if p.pro_id == st.session_state.get("picked_pro", {}).get(card.job_id)), None)
if picked:
    st.info(f"**Your pick from Find a pro: {picked.name}.** The agent still checks the license and open slots "
            "first, and may hold another licensed pro if your pick can't take this job.", icon=":material/person_check:")
top_l, top_r = st.columns([1.4, 1], gap="large")
with top_r:
    job_card(card, compact=True)
    if emergency:
        st.warning("Safety job: the agent may only shortlist licensed pros, and a person makes the final call.",
                   icon=":material/emergency_home:")
    with st.container(border=True):
        st.markdown(label("**Toolbox**", "**What the agent can do**"))
        toolbox = [("search_pros", "read", "Find a pro (Ch. 4)", "Search local pros"),
                   ("get_price_range", "read", "Fair price (Ch. 4)", "Look up the fair price range"),
                   ("check_license", "read", "Governance rule, A.R.S. 32-1121", "Check the Arizona license rule"),
                   ("check_availability", "read", "Mock calendar", "See open time slots"),
                   ("hold_slot", "mock write", "Session only, nothing real", "Hold a slot (demo, nothing real)"),
                   ("remember_preference", "proposal", "Homeowner memory, waits for you", "Suggest a preference you confirm")]
        st.dataframe(pd.DataFrame([{"Tool": n, "Kind": k, "Source": s} if annotations_on() else
                                   {"Tool": n, "What it does": d} for n, k, s, d in toolbox]),
                     hide_index=True, width="stretch")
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
        key = (card.job_id, cap, mem.homeowner_id, mem.paused)
        trace = st.session_state.traces.get(card.job_id)
        if not trace or trace[0] != key:
            tools = booking_agent.guarded_tools(card, pros, past, st.session_state.holds, emergency, memory=mem)
            steps = booking_agent.run(card, plan, tools=tools, max_steps=cap, emergency=emergency,
                                      memory_block=mem.context_block(),
                                      prefer=(profile.get("day"), profile.get("window")))
            st.session_state.traces[card.job_id] = (key, steps)
            hold = next((h for h in st.session_state.holds if h["job_id"] == card.job_id), None)
            if steps[-1].kind == "final" and hold:
                p = next(p for p in pros if p.pro_id == hold["pro_id"])
                row = mem.write("booked_pro", p.pro_id, f"{card.issue.lower()} with {p.name}, held {hold['slot']}",
                                "platform", {"job_id": card.job_id})
                if row["result"] == "active":
                    st.rerun()          # the sidebar memory panel rendered before this write; refresh it
        steps = st.session_state.traces[card.job_id][1]
        course_caption(f"Source: {steps[0].source}")

        for s in steps:
            if s.kind == "tool":
                with st.status(f"Step {s.n}  ·  {s.tool}", type="step", state="complete", expanded=s.n <= 2):
                    st.markdown(md(f":material/psychology: **{label('Thought.', 'Why.')}** {clean(s.thought)}"))
                    st.markdown(md(f":material/build: **{label('Action.', 'Did.')}** `{s.tool}`  ·  {args_line(s.args)}"))
                    st.markdown(f":material/visibility: **{label('Observation.', 'Found.')}**")
                    res = s.result
                    if isinstance(res, dict) and res.get("error"):
                        st.badge("Refused by a code guardrail", icon=":material/block:", color="red")
                        st.caption(safe_md(res["error"]))
                    elif s.tool == "search_pros":
                        df = pd.DataFrame(res)
                        if "bio_flag" in df:
                            st.badge("Injection screen fired on a pro bio", icon=":material/shield:", color="red",
                                     help="Instruction-like sentences were removed before the agent saw the bio.")
                        if not annotations_on():
                            df = df.drop(columns=["pro_id"], errors="ignore")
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
                    elif s.tool == "remember_preference":
                        ok = res.get("result") == "pending"
                        st.badge("Saved as a suggestion: confirm it in the memory panel" if ok else
                                 f"Memory write refused: {res.get('reason') or res.get('error')}",
                                 icon=":material/neurology:", color="violet" if ok else "red")
                    elif s.tool == "hold_slot":
                        st.badge(f"{res['slot']} held (mock)", icon=":material/event_available:", color="green")
            elif s.kind == "final":
                with st.status(f"Step {s.n}  ·  final answer", type="step", state="complete", expanded=True):
                    st.write(safe_md(s.result))
            elif s.kind == "nudge":
                with st.status(f"Step {s.n}  ·  reminded to use the tools", type="step", state="complete",
                               expanded=True):
                    st.markdown(md(f":material/psychology: **The agent wrote, instead of calling a tool:** "
                                   f"{clean(s.thought)}"))
                    st.caption(f"Code reminded it: {s.result}")
            elif s.kind == "escalate":
                with st.status(f"Step {s.n}  ·  handed back to a person", type="step", state="error", expanded=True):
                    st.markdown(f":material/psychology: {safe_md(s.thought)}")
                    st.write(safe_md(s.result))
            else:
                with st.status(f"Step {s.n}  ·  step cap reached", type="step", state="error", expanded=True):
                    st.write(safe_md(s.thought))

        tool_steps = [s for s in steps if s.kind == "tool"]
        with st.container(horizontal=True):
            st.metric("Steps used", f"{len(steps)} of {cap} max", border=True)
            st.metric("Tool calls", len(tool_steps), border=True)
            held_now = any(s.tool == "hold_slot" and "error" not in s.result for s in tool_steps)
            st.metric("Outcome", {"final": "Slot held" if held_now else "Nothing held", "cap": "Stopped by cap",
                                  "escalate": "Sent to a person"}.get(steps[-1].kind, "Done"), border=True)
        if steps[-1].kind == "final" and held_now:
            st.page_link("app_pages/negotiate.py", label="Settle the quote with this pro", icon=":material/handshake:")
            hold = next((h for h in st.session_state.holds if h["job_id"] == card.job_id), None)
            if picked and hold:
                st.caption(f":material/person_check: {'Held your pick.' if hold['pro_id'] == picked.pro_id else 'Held a different licensed pro than your pick: the trace shows why.'}")

with st.expander("Memory: what the agent was told", icon=":material/neurology:", expanded=status == "approved"):
    st.caption(label("Long-term memory shared with Find a pro and Negotiate (app/shared/memory.py), as in the Chapter 5 "
                     "lab. It goes into the agent's context inside <homeowner_memory> delimiters. After a hold, our code "
                     "(not the agent) saves the booking. The agent can only suggest a preference, and it waits for you.",
                     "What FixFair remembers about you is shared with search and negotiation. After a hold, FixFair "
                     "(not the agent) saves the booking. The agent can only suggest a preference, and it waits for you."))
    st.code(mem.context_block(), language=None)
    if profile.get("day") or profile.get("window"):
        st.caption(f"Slot preference from memory: {profile.get('day') or 'any day'}, "
                   f"{(profile.get('window') or 'any time').lower()}.")

next_step_link(PAGE)
chapter_footer()
