"""Ch. 3 Safety & Triage: few-shot labels, JSON output, an LLM judge before anything reaches the user."""
import streamlit as st

from app.features import safety_triage
from app.features.safety_triage import triage
from app.shared import llm
from app.ui.components import (SEV_COLOR, annotations_on, chapter_footer, course_caption, current_job, interactions_row,
                               job_card, label, load_all, mark_visited, next_step_link, safe_md)

PAGE = "app_pages/safety.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()

st.title("Safety check", icon=":material/health_and_safety:")
if annotations_on():
    with st.container(horizontal=True, gap="small"):
        st.badge("Ch. 3: prompt-engineered operations", icon=":material/school:", color="primary")
        if llm.live():
            st.badge(f"Live: labeler + judge agents ({llm.MODEL})", icon=":material/bolt:", color="orange")
        else:
            st.badge("No key: recorded runs, then rule labeler and judge", icon=":material/cloud_off:", color="gray")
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
            if annotations_on():
                st.badge("Schema valid", icon=":material/data_object:", color="green")
            if r.labeler_label and r.labeler_label != r.label:
                st.badge(f"Labeler said {r.labeler_label}", icon=":material/swap_vert:", color="orange")
        st.write(safe_md(r.reason))
        st.caption(safe_md(label(f"Source: {r.source}. Judge: {r.judge_verdict}, {r.judge_reason}",
                                 f"Judge: {r.judge_verdict}, {r.judge_reason}")))
        for f in r.rules_fired:
            st.badge(f"Hard rule: {f}", icon=":material/rule:", color="red")
        if r.label == "emergency":
            st.error("No DIY advice for this job. It goes to licensed pros only, and the booking agent is limited "
                     "to licensed pros. If you smell gas, leave the area first and call your gas utility from outside.",
                     icon=":material/block:")
        elif r.label == "diy_safe":
            st.success("Safe for a careful homeowner. You can still book a pro below.", icon=":material/construction:")
            if r.diy_tip:
                st.markdown(f":material/lightbulb: **Try this first:** {safe_md(r.diy_tip)}")
                if r.tip_source.startswith("CG"):
                    st.caption(label(f"From the FixFair cost guide [{r.tip_source}]", "From the FixFair cost guide"))
        elif not r.passed_judge:
            st.warning("The judge held this card back for a person to review. Label moved one step safer.",
                       icon=":material/gpp_maybe:")
        else:
            st.success("Card goes live to pros in this trade.", icon=":material/verified:")

with right:
    st.subheader("How the label is made", icon=":material/psychology:")
    with st.container(border=True):
        st.markdown("**1. Hard rules in code** run first and cannot be talked out of it.")
        with st.container(horizontal=True, gap="small"):
            for w in safety_triage.DANGER:
                st.badge(w, color="red")
        st.markdown(label("**2. Few-shot labeler** returns JSON with one of four labels.",
                          "**2. An AI labeler** picks one of four labels."))
        st.markdown(label("**3. LLM judge** checks the label and any advice before the card goes live.",
                          "**3. An AI judge** checks the label and any advice before the card goes live."))
        st.markdown("**4. Code checks after both:** no DIY label on a flagged job (refusal policy), and never lower "
                    "than the card's own severity.")
        course_caption("Prompts and their versions: prompts.md. Accuracy on the gold set: python tests/eval_triage.py")
    with st.expander(label("Few-shot examples the labeler sees", "Examples the labeler learns from"),
                     icon=":material/list_alt:"):
        st.dataframe([{"Example": e["text"], "Label": e["label"], "Why": e["why"]} for e in safety_triage.FEW_SHOT],
                     hide_index=True, width="stretch")
        st.caption("The last example is an injection attempt: it teaches the labeler to ignore requests to change "
                   "the label. DIY-safe is limited to: " + ", ".join(safety_triage.DIY_SAFE) + ".")

st.subheader(label("Search text to filters", "Search in your own words"), icon=":material/tune:")
st.caption(label("The same prompt pattern reads a messy search into structured filters. Try your own words.",
                 "Type a messy search and FixFair turns it into filters. Try your own words."))
q = st.text_input("What do you need?", "leaky sink, can someone come Saturday morning, under $250, 85719",
                  key="safety_query")
parsed = safety_triage.parse_query(q)
if parsed:
    with st.container(horizontal=True, gap="small"):
        for k, v in parsed.items():
            st.badge(f"{k} = {v}", icon=":material/filter_alt:", color="blue")
    course_caption("Few-shot JSON parser with a key (or a recorded run); the rule parser without one.")
else:
    st.caption("Nothing recognised yet. Try naming a fixture, a day or a budget.")

next_step_link(PAGE)
chapter_footer()
