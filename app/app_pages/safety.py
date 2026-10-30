"""Ch. 3 Safety & Triage: few-shot labels, JSON output, an LLM judge before anything reaches the user."""
import streamlit as st

from app.features.safety_triage import triage
from app.ui import demo_runs
from app.ui.components import (SEV_COLOR, chapter_footer, current_job, interactions_row, job_card, load_all,
                               mark_visited, next_step_link)

PAGE = "app_pages/safety.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()

st.title("Safety check", icon=":material/health_and_safety:")
with st.container(horizontal=True, gap="small"):
    st.badge("Ch. 3: prompt-engineered operations", icon=":material/school:", color="primary")
    st.badge("Rule stand-in running; LLM judge with issue #5", icon=":material/construction:", color="gray")
st.caption("Every job card gets a label (emergency, urgent, routine, DIY-safe) and a judge's verdict before it is "
           "shown to pros. A gas smell or sparking outlet never gets DIY advice.")
interactions_row([(1, "the job card from Snap & scope goes through the judge; only passing cards go live")])

r = triage(card)
live = r.passed_judge

left, right = st.columns([1.3, 1], gap="large")
with left:
    st.subheader("Incoming job card", icon=":material/input:")
    job_card(card, live=live, compact=True)

    st.subheader("Verdict", icon=":material/gavel:")
    with st.container(border=True):
        with st.container(horizontal=True, gap="small"):
            st.badge(f"Label: {r.label}", color=SEV_COLOR.get(r.label, "gray"), icon=":material/label:")
            st.badge("Judge: pass" if r.passed_judge else "Judge: fail",
                     icon=":material/check_circle:" if r.passed_judge else ":material/cancel:",
                     color="green" if r.passed_judge else "red")
            st.badge("Schema valid", icon=":material/data_object:", color="green")
        st.write(r.reason)
        if r.label == "emergency":
            st.error("No DIY advice for this job. It goes to licensed pros only, and the booking agent is limited "
                     "to licensed pros. If you smell gas, leave the area first and call your gas utility from outside.",
                     icon=":material/block:")
        elif r.label == "diy_safe":
            st.success("Safe for a careful homeowner. FixFair can show a short how-to.", icon=":material/construction:")
        else:
            st.success("Card goes live to pros in this trade.", icon=":material/verified:")

with right:
    st.subheader("How the label is made", icon=":material/psychology:")
    with st.container(border=True):
        st.markdown("**1. Hard rules in code** run first and cannot be talked out of it.")
        with st.container(horizontal=True, gap="small"):
            for w in ["gas", "sparking", "exposed wire", "smoke", "structural", "panel"]:
                st.badge(w, color="red")
        st.markdown("**2. Few-shot labeler** returns JSON with one of four labels.")
        st.markdown("**3. LLM judge** checks the label and any advice before the card goes live.")
        st.caption("Steps 2 and 3 are placeholders until issue #5. Their prompts go in prompts.md with two versions each.")
    with st.expander("Few-shot examples the labeler will see (draft)", icon=":material/list_alt:"):
        st.dataframe([
            {"Example": "I smell gas by the stove", "Label": "emergency"},
            {"Example": "Breaker keeps tripping when the microwave runs", "Label": "urgent"},
            {"Example": "AC blowing warm air, 104 outside", "Label": "urgent"},
            {"Example": "Bathroom faucet drips a little", "Label": "diy_safe"},
            {"Example": "Closet door rubs the frame", "Label": "routine"},
        ], hide_index=True, width="stretch")

st.subheader("Search text to filters", icon=":material/tune:")
st.caption("The same prompt pattern reads a messy search into structured filters. Try your own words.")
q = st.text_input("What do you need?", "leaky sink, can someone come Saturday morning, under $250, 85719",
                  key="safety_query")
parsed = demo_runs.parse_query(q)
if parsed:
    with st.container(horizontal=True, gap="small"):
        for k, v in parsed.items():
            st.badge(f"{k} = {v}", icon=":material/filter_alt:", color="blue")
    st.caption("Read by the rule stand-in. The few-shot JSON parser replaces it with issue #5.")
else:
    st.caption("Nothing recognised yet. Try naming a fixture, a day or a budget.")

next_step_link(PAGE)
chapter_footer()
