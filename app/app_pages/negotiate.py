"""Ch. 6 Quote Negotiation (issue #4): a homeowner agent and a pro agent (app/features/negotiation.py) over one
shared deal, a license gate, an approval gate before the mock deposit, and a monitoring view."""
import altair as alt
import pandas as pd
import streamlit as st

from app.features import negotiation
from app.features.find_pro import search_pros
from app.shared.governance import LICENSE_LIMIT, license_check
from app.shared.schemas import Deal
from app.ui import demo_runs
from app.ui.components import (annotations_on, chapter_footer, course_caption, current_job, interactions_row, label,
                               load_all, mark_visited, md, memory_store, next_step_link, require_released, safe_md)

PAGE = "app_pages/negotiate.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()
st.session_state.setdefault("neg_log", [])

st.title("Negotiate", icon=":material/handshake:")
if annotations_on():
    with st.container(horizontal=True, gap="small"):
        st.badge("Ch. 6: multi-agent, two sides", icon=":material/school:", color="primary")
        st.badge("Two LLM agents, code guardrails", icon=":material/smart_toy:", color="violet")
st.caption(label("Two agents with their own system prompts, one for the homeowner and one for the pro, trade offers over "
                 "one shared deal. Code, not the agents, checks the Arizona license rule. Then a person approves the "
                 "deposit.",
                 "One AI agent works for you and one for the pro. They trade offers on one shared deal. FixFair checks "
                 "the Arizona license rule, then you approve the deposit."))
interactions_row([(4, "the fair price range opens the bidding; the agreed price goes through the license gate"),
                  (5, "your remembered budget caps the homeowner agent; an approved deposit is saved to memory")])
mem = memory_store()
remembered_budget = mem.profile().get("budget")

require_released(card)
# ---- who are we negotiating with --------------------------------------------------------------
trade_pros = [p for p, _ in search_pros(card, pros, k=10)]
if not trade_pros:
    st.info("No pros in this trade yet.", icon=":material/info:")
    st.stop()
held = next((h for h in st.session_state.holds if h["job_id"] == card.job_id), None)
pro_key = f"neg_pro_{card.job_id}"
if pro_key not in st.session_state:
    st.session_state[pro_key] = held["pro_id"] if held else trade_pros[0].pro_id

low, high, comp_ids, anchor_src = demo_runs.anchor_for(card, past)
# the remembered budget is for small repairs: it never applies to jobs whose fair range reaches the license limit
budget = remembered_budget if remembered_budget and high and high < LICENSE_LIMIT else None

tab_deal, tab_monitor = st.tabs([":material/forum: Negotiation", ":material/monitoring: Monitoring view"])

with tab_deal:
    c1, c2, c3 = st.columns([2, 1, 1], vertical_alignment="bottom")
    c1.selectbox("Pro", [p.pro_id for p in trade_pros], key=pro_key,
                 format_func=lambda pid: next(f"{p.name}{label(f' ({pid})', '')} · "
                                              f"{'ROC licensed' if p.licensed_roc else 'no ROC license'} · {p.rating}"
                                              for p in trade_pros if p.pro_id == pid))
    rounds = c2.number_input("Round cap", 2, 6, 4, key="round_cap",
                             help=label("Hard cap on the agent loop.", "The most rounds the agents can go."))
    c3.caption(md(label(f"Opening anchor: **${low:,.0f} to ${high:,.0f}**, from {anchor_src} "
                        + ", ".join(f"[{c}]" for c in comp_ids[:4]) + ("..." if len(comp_ids) > 4 else ""),
                        f"Opening anchor: **${low:,.0f} to ${high:,.0f}**, from the fair price range")) if high else
               "No close past job, so there is no fair range to anchor on.")
    pro = next(p for p in trade_pros if p.pro_id == st.session_state[pro_key])
    if held and held["pro_id"] == pro.pro_id:
        st.badge(f"Pro and slot handed over by the booking agent: {held['slot']}", icon=":material/input:", color="violet")
    if budget:
        st.badge(md(f"Budget from your memory: up to ${budget:,.0f}"), icon=":material/neurology:", color="violet",
                 help="It can only lower the homeowner agent's limit, never raise it. "
                      "The price the agents settle on can still vary.")
    elif remembered_budget:
        st.caption(md(f":material/neurology: Your remembered budget (${remembered_budget:,.0f}) is for small repairs, "
                      f"so it doesn't apply to a job whose fair range reaches ${LICENSE_LIMIT:,}."))

    turns = negotiation.negotiate(Deal(job_id=card.job_id, pro_id=pro.pro_id, price=low, scope=card.issue,
                                       when=held["slot"] if held else "to agree"), price_anchor=low,
                                  rounds=int(rounds), ceiling=high, card=card, pro=pro, comps=comp_ids,
                                  budget=budget)
    course_caption(f"Source: {turns[0].get('source', 'scripted replay')}")

    agreed = next((t for t in turns if t.get("agreed")), None)
    final_price = agreed["price"] if agreed else None

    run_key = (card.job_id, pro.pro_id, int(rounds), budget)
    if not any(r["key"] == run_key for r in st.session_state.neg_log):
        ok_lic = license_check(final_price, pro.licensed_roc)[0] if final_price else None
        st.session_state.neg_log.append({"key": run_key, "Job": card.job_id, "Pro": pro.pro_id, "ZIP": card.zip_code,
                                         "Rounds": max(t["round"] for t in turns), "Agreed": bool(agreed),
                                         "Price": final_price, "License gate": {True: "pass", False: "blocked",
                                                                                 None: "not reached"}[ok_lic]})

    chat, deal_col = st.columns([1.6, 1], gap="large")
    with chat:
        st.subheader("Conversation", icon=":material/forum:")
        avatars = {"homeowner": ":material/home:", "pro": ":material/engineering:", "system": ":material/gavel:"}
        names = {"homeowner": "Homeowner agent", "pro": f"Pro agent for {pro.name}", "system": "Platform"}
        for t in turns:
            with st.chat_message(names[t["side"]], avatar=avatars[t["side"]]):
                with st.container(horizontal=True, gap="small"):
                    st.caption(f"**{names[t['side']]}**  ·  round {t['round']}")
                    if t.get("price"):
                        st.badge(f"${t['price']:,}", color="blue" if t["side"] == "homeowner" else "orange")
                    if t.get("agreed"):
                        st.badge("Agreed", icon=":material/handshake:", color="green")
                    if t.get("guardrail"):
                        st.badge("Guardrail", icon=":material/shield:", color="red", help=t["guardrail"])
                    if t.get("screened"):
                        st.badge("Screened", icon=":material/filter_alt:", color="orange", help=t["screened"])
                if t.get("overridden") and t.get("words_disagree", True):   # words say one price, code set another
                    st.warning(md(t["overridden"]), icon=":material/shield:")
                    st.caption(f"What the agent wrote (not its offer): ~~{safe_md(t['text'])}~~")
                else:
                    st.write(safe_md(t["text"]))
                    if t.get("overridden"):
                        st.warning(md(t["overridden"]), icon=":material/shield:")
                if t.get("guardrail") and not t.get("overridden"):
                    st.caption(md(f"Code guardrail: {t['guardrail']}"))

    with deal_col:
        st.subheader("Shared deal", icon=":material/description:")
        with st.container(border=True):
            st.metric("Price", md(f"${final_price:,}") if final_price else "No deal yet",
                      delta=(f"{(final_price - high) / high:+.0%} vs top of range"
                             if final_price and high and abs(final_price - high) / high >= 0.01 else None),
                      delta_color="inverse")
            st.markdown(f"**Scope.** {card.issue}, parts: {', '.join(card.parts) or 'none'}")
            st.markdown(f"**When.** {held['slot'] if held else 'to agree'}")
            st.markdown(f"**Pro.** {pro.name}")
            with st.container(horizontal=True, gap="small"):
                st.badge("ROC licensed" if pro.licensed_roc else "No ROC license",
                         color="green" if pro.licensed_roc else "orange", icon=":material/badge:")
                st.badge(f"{max(t['round'] for t in turns)} of {int(rounds)} rounds", icon=":material/timer:", color="gray")
        offers = pd.DataFrame([{"Turn": i + 1, "Offer": t["price"],
                                "Side": "Homeowner" if t["side"] == "homeowner" else "Pro"}
                               for i, t in enumerate(turns) if t.get("price")])
        if not offers.empty:
            st.altair_chart(alt.Chart(offers).mark_line(point=True).encode(
                x=alt.X("Turn:O", title="Message"), y=alt.Y("Offer:Q", title="Offer ($)", scale=alt.Scale(zero=False)),
                color=alt.Color("Side:N", legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Side", alt.Tooltip("Offer:Q", format="$,.0f")]).properties(height=200), width="stretch")

    # ---- gates ---------------------------------------------------------------------------------
    st.subheader("Before any money moves", icon=":material/verified_user:")
    g1, g2 = st.columns(2, gap="large")
    with g1, st.container(border=True, height="stretch"):
        st.markdown(label("**Gate 1: Arizona license rule** (code check, A.R.S. 32-1121)",
                          "**Gate 1: Arizona license rule** (A.R.S. 32-1121)"))
        if not final_price:
            st.badge("Not reached: no agreed price", color="gray")
            ok = False
        else:
            ok, msg = license_check(final_price, pro.licensed_roc)
            st.badge("Passes" if ok else "Blocked", color="green" if ok else "red",
                     icon=":material/verified:" if ok else ":material/gpp_bad:")
            st.caption(md(msg))
            if not ok:
                licensed = [p for p in trade_pros if p.licensed_roc]

                def _switch(pid: str) -> None:
                    st.session_state[pro_key] = pid

                if licensed:
                    st.button(f"Renegotiate with {licensed[0].name} (licensed)", icon=":material/swap_horiz:",
                              on_click=_switch, args=(licensed[0].pro_id,))
        st.caption(f"Jobs of ${LICENSE_LIMIT:,} or more, labor plus materials, need a Registrar of Contractors license.")

    with g2, st.container(border=True, height="stretch"):
        st.markdown("**Gate 2: your approval** (the agents cannot pay)")
        paid = next((d for d in st.session_state.deposits if d["job_id"] == card.job_id and d["pro_id"] == pro.pro_id), None)
        if paid:
            st.success(md(f"Mock deposit of ${paid['amount']:,} recorded for {pro.name}. No real money moved."),
                       icon=":material/receipt_long:")
            st.caption(md(label(f"Deal: ${paid['price']:,}  ·  approved_by_human = True",
                                f"Deal: ${paid['price']:,}  ·  approved by you")))
            st.page_link("app_pages/feedback.py", label="Job done? Rate it", icon=":material/reviews:")
        elif not ok:
            st.caption("Opens once a deal exists and passes the license rule.")
            st.button("Approve mock deposit", icon=":material/lock:", disabled=True, key="dep_disabled")
        else:
            deposit = round(final_price * 0.1)
            st.write(md(f"Approve a **${deposit:,}** mock deposit (10 percent of ${final_price:,}) to {pro.name}?"))

            def _approve() -> None:
                st.session_state.deposits.append({"job_id": card.job_id, "pro_id": pro.pro_id,
                                                  "homeowner_id": st.session_state.get("homeowner_id", "HO1"),
                                                  "price": final_price, "amount": deposit})
                memory_store().write("deal", pro.pro_id, f"{card.issue.lower()}, ${final_price:,} agreed with {pro.name}",
                                     "platform", {"job_id": card.job_id, "price": final_price})

            with st.container(horizontal=True):
                st.button("Approve deposit", type="primary", icon=":material/payments:", on_click=_approve)
                st.button("Not now", icon=":material/close:")

with tab_monitor:
    st.caption("What the trust team would watch in production. Session numbers come from the runs above.")
    log = pd.DataFrame(st.session_state.neg_log).drop(columns=["key"]) if st.session_state.neg_log else pd.DataFrame()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Negotiations run", len(log), border=True)
    m2.metric("Agreement rate", f"{log.Agreed.mean():.0%}" if len(log) else "n/a", border=True)
    m3.metric("Blocked by license gate", int((log["License gate"] == "blocked").sum()) if len(log) else 0, border=True)
    m4.metric("Deposits approved", len(st.session_state.deposits), border=True)

    pj = pd.DataFrame([j.model_dump() for j in past])
    by_zip = pj.groupby(["zip_code", "trade"], as_index=False).final_price.median()
    by_zip = by_zip[by_zip.final_price < 2000]
    st.markdown("**Median past price by ZIP code and trade** (watch for neighborhoods that pay more for the same job)")
    st.altair_chart(alt.Chart(by_zip).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("zip_code:N", title="ZIP code"), y=alt.Y("final_price:Q", title="Median price ($)"),
        xOffset="trade:N", color=alt.Color("trade:N", title="Trade"),
        tooltip=["zip_code", "trade", alt.Tooltip("final_price:Q", format="$,.0f")]).properties(height=260),
        width="stretch")
    st.caption("One replacement job over $2,000 is left out so the repair prices stay readable.")
    if len(log):
        st.markdown("**Negotiation log**")
        st.dataframe(log if annotations_on() else log.drop(columns=["Job", "Pro"]), hide_index=True, width="stretch",
                     column_config={"Price": st.column_config.NumberColumn(format="$%d")})

next_step_link(PAGE)
chapter_footer()
