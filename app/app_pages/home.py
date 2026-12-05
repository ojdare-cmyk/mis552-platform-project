"""Landing page: the pitch, the guided demo path, and the integration map."""
import pandas as pd
import streamlit as st

from app.ui.components import INTERACTIONS, STEPS, annotations_on, chapter_footer, current_job, job_card, label, load_all

jobs, pros, past = load_all()
card = current_job()

st.title("FixFair", icon=":material/home_repair_service:")
st.markdown("#### Snap a photo of what is broken. Get a clear job card, a safety check, a fair price "
            "from real past Tucson jobs and a matched local pro, with a person approving before any money moves.")
ON = annotations_on()
with st.container(horizontal=True, gap="small"):
    if ON:
        st.badge("Two-sided marketplace: homeowners and pros", icon=":material/storefront:", color="primary")
        st.badge("Five AI features, one per chapter (2 to 6)", icon=":material/school:", color="blue")
        st.badge("Governance layer (Ch. 7)", icon=":material/policy:", color="green")
        st.badge("Synthetic data, mock tools", icon=":material/science:", color="gray")
    else:
        st.badge("Safety check on every request", icon=":material/health_and_safety:", color="green")
        st.badge("Fair prices from real past jobs", icon=":material/price_check:", color="primary")
        st.badge("Arizona license rule enforced", icon=":material/verified:", color="blue")
        st.badge("You approve before money moves", icon=":material/front_hand:", color="orange")

with st.container(horizontal=True):
    st.metric("Local pros", len(pros), border=True, help="data/pros.json" if ON else None)
    st.metric(label("Past Tucson jobs (price evidence)", "Past Tucson jobs behind our prices"), len(past), border=True,
              help="data/past_jobs.json" if ON else None)
    if ON:
        st.metric("Sample job requests", len(jobs), border=True, help="data/sample_jobs.json")
        st.metric("Agents with their own prompts", 3, border=True,
                  help="Booking agent, homeowner agent, pro agent (plus the safety judge)")
    else:
        st.metric("ROC-licensed pros", sum(p.licensed_roc for p in pros), border=True)
        st.metric("Trades covered", len({p.trade for p in pros}), border=True)

st.subheader(label("Guided demo", "How it works"), icon=":material/route:")
st.caption(f"Follow one request through the whole platform. Right now that is **{card.job_id}: {card.issue}**. "
           "Change it in the sidebar at any time." if ON else
           f"Follow one repair from photo to booked pro. Right now: **{card.issue}**. Pick another job in the sidebar.")

blurbs = {
    "Snap & scope": "Photo plus one sentence becomes a structured job card. Blurry photo? It asks for a wider shot.",
    "Safety check": "Few-shot labels and a judge. Gas or sparks never get DIY advice; only passing cards go live.",
    "Find a pro": "Search pros with a reason for every match, and a fair price range with cited past jobs.",
    "Booking agent": "Shows its plan, waits for your approval, then works through five mock tools. Every step on a timeline.",
    "Negotiate": "A homeowner agent and a pro agent settle the quote. License gate at $1,000, then your approval.",
    "Trust & governance": "Risk register, PII redaction, an injection attack defended, and what is never automated.",
}
rows = [STEPS[:3], STEPS[3:]]
for row in rows:
    cols = st.columns(3)
    for col, (f, t, ch, ic) in zip(cols, row):
        with col.container(border=True, height="stretch"):
            n = [s[0] for s in STEPS].index(f) + 1
            st.markdown(f"**{n}. {t}**")
            with st.container(horizontal=True, gap="small"):
                if ON:
                    st.badge(ch, color="primary")
                if f in st.session_state.visited:
                    st.badge("Visited", icon=":material/check:", color="green")
            st.caption(blurbs[t])
            st.page_link(f, label=f"Open {t.lower()}", icon=ic)

if not ON:
    st.subheader("From photo to booked pro", icon=":material/hub:")
    st.mermaid_chart(
        """
        flowchart LR
            A[Your photo and one sentence] --> B[Job card]
            B --> C{Safety check}
            C -- safe to list --> D[Matched pros + fair price]
            C -- gas, sparks, structural --> L[Licensed pros only]
            L --> D
            D --> E[Booking agent holds a slot]
            E --> F[Agents settle the quote]
            F --> G{License rule}
            G -- passes --> H[You approve the deposit]
        """,
    )
if ON:                                   # grading view: chapter-labeled map and the interaction list
    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("How the pieces feed each other", icon=":material/hub:")
        st.mermaid_chart(
            """
            flowchart LR
                A[Snap & scope<br/>Ch. 2] -- job card --> B[Safety judge<br/>Ch. 3]
                B -- passing cards only --> C[Find a pro + fair price<br/>Ch. 4]
                C -- search and price tools --> D[Booking agent<br/>Ch. 5]
                C -- price anchor --> E[Negotiation<br/>Ch. 6]
                D -- held pro and slot --> E
                E -- agreed terms --> F{License gate}
                F -- passes --> G[Your approval]
                G --> H[(Mock deposit)]
                X[Governance layer, Ch. 7: PII redaction, injection screen, review boundary] -.-> B
                X -.-> C
                X -.-> E
            """,
        )
    with right:
        st.subheader("Cross-component interactions", icon=":material/link:")
        st.caption("The brief needs three or more. Each one shows up as a purple badge on the page where it fires.")
        st.dataframe(
            pd.DataFrame([{"#": n, "What feeds what": t,
                           "Where to watch it": w}
                          for (n, t), w in zip(INTERACTIONS.items(),
                                               ["Safety check page: Live badge on the card",
                                                "Find a pro page: query prefilled from the card",
                                                "Booking agent page: tool steps in the trace",
                                                "Negotiate page: opening offer and license gate"])]),
            hide_index=True, width="stretch",
        )

st.subheader(label("The request we are following", "Your request"), icon=":material/assignment:")
job_card(card, compact=True)

if ON:                                   # stakeholder map: for graders
    with st.expander("Who the platform serves", icon=":material/groups:", expanded=False):
        st.dataframe(pd.DataFrame([
            {"Stakeholder": "Homeowners and renters", "Goal": "Fixed fast at a fair price", "Pain point": "Can't describe the problem or judge a quote", "Served by": "Snap & Scope, Fair Price, Booking Agent"},
            {"Stakeholder": "Service pros", "Goal": "Good-fit jobs", "Pain point": "Vague requests, wasted leads", "Served by": "Job cards, Negotiation"},
            {"Stakeholder": "Landlords and property managers", "Goal": "Many jobs, compliant pros", "Pain point": "Volume and license risk", "Served by": "Booking Agent, license check"},
            {"Stakeholder": "Platform trust and safety team", "Goal": "A safe, honest marketplace", "Pain point": "Unsafe DIY advice, unlicensed work", "Served by": "Safety judge, review queue"},
            {"Stakeholder": "AZ Registrar of Contractors (indirect)", "Goal": "License law followed", "Pain point": "Unlicensed work over the limit", "Served by": "License gate"},
        ]), hide_index=True, width="stretch")
        st.caption("The stakeholder analysis is the team's own work under the course AI policy.")

chapter_footer()
