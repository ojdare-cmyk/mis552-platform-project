"""FixFair app shell. Owner: Dami (shell and integration).
Each tab calls one feature module in app/features/. Cached demo mode needs no API key."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st
from app.shared import data
from app.shared.governance import license_check, redact
from app.features.safety_triage import triage
from app.features.find_pro import search_pros, price_range

st.set_page_config(page_title="FixFair", page_icon=":material/handyman:", layout="wide")

@st.cache_data
def load():
    return data.sample_jobs(), data.pros(), data.past_jobs()

jobs, pros, past = load()

with st.sidebar:
    st.title("FixFair")
    st.caption("Tucson home repair marketplace")
    st.badge("Cached demo mode, sample data", icon=":material/cloud_off:", color="gray")
    st.caption("MIS 552 Group 1: Dami, Sruti, Reid, Sharaan")

SEV = {"emergency": "red", "urgent": "orange", "routine": "blue"}

tabs = st.tabs([":material/photo_camera: Snap & Scope", ":material/health_and_safety: Safety check",
                ":material/search: Find a pro", ":material/smart_toy: Booking agent",
                ":material/handshake: Negotiate", ":material/policy: Trust & governance"])

with tabs[0]:
    st.subheader("Snap & Scope (Ch. 2)")
    st.caption("Owner: Sruti. Today: sample job cards. Next: a photo plus one sentence goes to a vision model.")
    card = st.selectbox("Sample job", jobs, format_func=lambda j: f"{j.job_id}: {j.description}")
    st.session_state.card = card
    with st.container(border=True):
        st.markdown(f"**{card.issue}**")
        with st.container(horizontal=True):
            st.badge(card.trade, icon=":material/build:")
            st.badge(card.severity, color=SEV[card.severity])
            st.badge(f"ZIP {card.zip_code}", color="gray")
            for f in card.safety_flags:
                st.badge(f"Safety: {f}", icon=":material/warning:", color="red")
        st.caption(f"About {card.est_hours:g} hours. Parts: {', '.join(card.parts) or 'none'}")

with tabs[1]:
    st.subheader("Safety & Triage (Ch. 3)")
    st.caption("Owner: Dami. Today: rule-based stand-in. Next: few-shot JSON labels plus an LLM judge.")
    card = st.session_state.card
    r = triage(card)
    with st.container(border=True):
        st.markdown(f"**{card.issue}**")
        st.badge(r.label, color="red" if r.label == "emergency" else "green")
        st.write(r.reason)
        if r.label == "emergency":
            st.error("No DIY advice. This job goes to a licensed pro only.", icon=":material/block:")

with tabs[2]:
    st.subheader("Find a pro + fair price (Ch. 4)")
    st.caption("Owner: Reid. Today: same-trade match and quartile price range. Next: BM25 + embeddings and RAG.")
    card = st.session_state.card
    pr = price_range(card, past)
    if pr:
        st.metric("Fair price range", f"${pr.low:,.0f} to ${pr.high:,.0f}")
        with st.expander(f"Based on {len(pr.comparables)} past Tucson jobs"):
            st.table([{"Job": j.job_id, "Issue": j.issue, "ZIP": j.zip_code, "Price": f"${j.final_price:,.0f}"}
                      for j in past if j.job_id in pr.comparables])
    for p, why in search_pros(card, pros):
        with st.container(border=True):
            st.markdown(f"**{p.name}**  ·  {p.rating} :material/star:  ·  ${p.hourly_rate}/hr")
            st.badge("ROC licensed" if p.licensed_roc else "No ROC license",
                     color="green" if p.licensed_roc else "orange")
            st.caption(f"Why this match: {why}")

with tabs[3]:
    st.subheader("Booking agent (Ch. 5)")
    st.info("Owner: Sharaan. Plan, human approval, then a ReAct loop over five mock tools with a trace timeline. Arrives Nov 9 to 15.",
            icon=":material/schedule:")

with tabs[4]:
    st.subheader("Quote negotiation (Ch. 6)")
    st.info("Owner: Sharaan. A homeowner agent and a pro agent settle the quote; approval gate before the mock deposit. Arrives Nov 16 to 22.",
            icon=":material/schedule:")
    st.markdown("**The license gate already works:**")
    price = st.number_input("Agreed price ($)", value=1200, step=50)
    licensed = st.toggle("Pro holds an ROC license", value=False)
    ok, msg = license_check(price, licensed)
    (st.success if ok else st.error)(msg)

with tabs[5]:
    st.subheader("Trust & governance (Ch. 7)")
    st.caption("Owner: Dami. PII redaction runs before every model call.")
    txt = st.text_area("Try it", "Call me at 520-555-0134 or jo@example.com, I'm at 1200 Speedway Blvd.")
    st.code(redact(txt), language=None)
