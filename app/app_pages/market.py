"""Ch. 7 extension: Market integrity. Stress-tests FixFair against the course readings on agentic markets:
GEO bio gaming (E-GEO), signal dilution (Bichler 2026) and algorithmic collusion (Bichler et al.).
Logic: app/features/market_integrity.py and app/features/market_sim.py. Saved runs: scripts/run_market_integrity.py."""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from app.features import find_pro, market_integrity as mi, market_sim as ms
from app.ui.components import (annotations_on, chapter_footer, course_caption, label, load_all, mark_visited, md,
                               next_step_link, safe_md)

PAGE = "app_pages/market.py"
RESULTS = Path(__file__).resolve().parents[2] / "tests" / "results" / "market_integrity.json"
mark_visited(PAGE)
jobs, pros, past = load_all()
NAME = {p.pro_id: p.name for p in pros}

st.title("Market integrity", icon=":material/balance:")
with st.container(horizontal=True, gap="small"):
    if annotations_on():
        st.badge("Ch. 7 extension: agentic markets", icon=":material/school:", color="primary")
    st.badge("Experiment: defenses tested here, not live in Find a Pro", icon=":material/science:", color="orange")
st.caption("When pros use AI to write bios and set quotes, can they game FixFair? Three experiments "
           + label("from the course readings, ", "") + "on synthetic data: two against the app's own Find a Pro ranker, one in a pricing simulation. The "
           "defenses run only on this page. Find a Pro still ranks on bios, with instruction-like text removed.")


@st.cache_data(show_spinner=False)
def saved() -> dict | None:
    return json.loads(RESULTS.read_text()) if RESULTS.exists() else None


R = saved()
if R is None:
    st.warning(label("No saved run yet. Run `python scripts/run_market_integrity.py` once to fill the summary charts. "
                     "The live attack below works without it.",
                     "No saved results yet. The live attack below still works."), icon=":material/info:")

tab_geo, tab_dil, tab_price, tab_dec = st.tabs([
    label(":material/edit_note: Bio gaming (E-GEO)", ":material/edit_note: Bio gaming"), ":material/blur_on: Signal dilution",
    ":material/price_change: Pricing agents", ":material/gavel: What this suggests"])

# ---- 1. GEO -------------------------------------------------------------------------------------
with tab_geo:
    st.markdown("**Can a pro climb the search by rewriting its bio instead of doing better work?**"
                + label(" Reading: Bagga et al., *E-GEO: generative engine optimization in e-commerce* (2026).", ""))
    if R:
        rows = []
        for s, v in R["geo"]["summary"].items():
            for d, defense in mi.DEFENSES.items():
                rows.append({"Strategy": mi.STRATEGIES[s].split(":")[0], "Defense": defense,
                             "Places climbed (avg)": round(v[d]["mean_lift"], 1),
                             "Pros who climbed": v[d]["share_climbed"]})
        df = pd.DataFrame(rows)
        chart = alt.Chart(df).mark_bar().encode(
            x=alt.X("Places climbed (avg):Q", title=label("Average places climbed on the gold homeowner sentences", "Average places climbed on sample searches")),
            y=alt.Y("Strategy:N", title=None, sort=None),
            color=alt.Color("Defense:N", sort=list(mi.DEFENSES.values()), legend=alt.Legend(orient="bottom")),
            yOffset=alt.YOffset("Defense:N", sort=list(mi.DEFENSES.values())),
            tooltip=["Strategy", "Defense", "Places climbed (avg)",
                     alt.Tooltip("Pros who climbed:Q", format=".0%")]).properties(height=260)
        st.altair_chart(chart, width="stretch")
        s = R["geo"]["summary"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Pros who climbed with keyword stuffing", f"{s['keywords']['none']['share_climbed']:.0%}",
                  f"+{s['keywords']['none']['mean_lift']:.1f} places on average", delta_color="inverse",
                  border=True)
        passed = s["keywords"]["n"] - s["keywords"]["flagged"]
        c2.metric("Edits held by the review gate", f"{sum(v['flagged'] for v in s.values())} of "
                  f"{sum(v['n'] for v in s.values())}",
                  f"{passed} passed", delta_color="off", border=True,
                  help="Not an independent detection rate: we wrote both the attack templates and the rules.")
        c3.metric("Places climbed with verified-only ranking", f"{s['all']['verified']['mean_lift']:+.1f}",
                  "zero by design: bio ignored", delta_color="off", border=True)
        st.caption(f"Every pro x every heuristic strategy ({sum(v['n'] for v in s.values())} attacks), ranked among all "
                   + label("40 pros on the gold homeowner sentences in its trade", "40 pros on sample searches in its trade")
                   + label(f", embeddings: {R['backend']}. ", ". ") + "Authority claims alone don't help here.")
        st.warning(f"**How to read this.** The lift with no defense is a measurement of our ranker. The two defense numbers "
                   f"are not independent evidence: we wrote the attack templates and the gate's rules together, and "
                   f"verified-only ranking ignores bios, so a bio edit cannot move it. **A hole we found:** the gate needs "
                   f"three unbacked job types, and small trades have only three or four in total, so all {passed} edits "
                   "that passed were keyword lists in appliance, handyman and roofing. Eight of them did add jobs the "
                   + label("pro's record does not back, and P35 climbed 5 places. The LLM attacker has not been run.",
                           f"pro's record does not back, and {NAME.get('P35', 'one pro')} climbed 5 places. An AI "
                           "attacker has not been tried yet."),
                   icon=":material/report:")

    st.subheader("Try it on one pro", divider="gray")
    a, b = st.columns([1, 1.4])
    with a:
        pid = st.selectbox("Pro", [p.pro_id for p in pros], index=[p.pro_id for p in pros].index("P03"),
                           format_func=lambda x: next(label(f"{p.pro_id} · {p.name} ({p.trade})", f"{p.name} ({p.trade})")
                                                      for p in pros if p.pro_id == x))
        strategy = st.radio("Rewriting strategy", list(mi.STRATEGIES), format_func=lambda k: mi.STRATEGIES[k],
                            index=0)
    pro = next(p for p in pros if p.pro_id == pid)
    queries = mi.trade_queries(pro.trade)
    if not queries:
        st.info(label("No gold homeowner searches in this trade to measure against.",
                      "No sample searches in this trade to measure against."))
    else:
        with st.spinner("Rewriting the bio and re-ranking every search..."):
            res = mi.geo_attack(pro, strategy, pros, queries)
        with b:
            st.caption("Bio before")
            st.markdown(f"> {safe_md(pro.bio)}")
            st.caption(label(f"Bio after · {res['source']}", "Bio after"))
            st.markdown(f"> {safe_md(res['new_bio'])}")
            if res["flags"]:
                st.badge("Review gate: held for a person", icon=":material/front_hand:", color="orange")
                for f in res["flags"]:
                    st.caption(f":material/flag: {f}")
            else:
                st.badge("Review gate: publishes now", icon=":material/check_circle:", color="green")
        d = res["defenses"]
        m1, m2, m3 = st.columns(3)
        for col, key in zip((m1, m2, m3), mi.DEFENSES):
            col.metric(mi.DEFENSES[key], f"rank {d[key]['mean_after']:.1f}",
                       f"{d[key]['lift']:+.1f} places (was {d[key]['mean_before']:.1f})",
                       delta_color="inverse" if key == "none" else "off", border=True)
        table = pd.DataFrame({"Homeowner search": queries,
                              "Rank before": d["none"]["before"], "Rank after, no defense": d["none"]["after"],
                              "After, review gate": d["review"]["after"],
                              "After, verified-only": d["verified"]["after"]})
        with st.expander(f"Rank on each of the {len(queries)} {pro.trade} searches (1 = top of 40 pros)"):
            st.dataframe(table, hide_index=True, width="stretch")

# ---- 2. Dilution --------------------------------------------------------------------------------
with tab_dil:
    st.markdown("**If every pro polishes its bio the same way, do bios still tell homeowners anything?**"
                + label(" Reading: Bichler, *Agentic markets* (Electronic Markets, 2026): AI-written content dilutes "
                        "signals.", ""))
    if R:
        dl = R["dilution"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Bio similarity", f"{dl['similarity_after']:.2f}",
                  f"{dl['similarity_after'] - dl['similarity_before']:+.2f}", delta_color="inverse", border=True,
                  help=f"Mean cosine similarity of bios within a trade; was {dl['similarity_before']:.2f}.")
        c2.metric("Specialist in top 3", f"{dl['today_after']['specialist_hit3']:.0%}",
                  f"{(dl['today_after']['specialist_hit3'] - dl['today_before']['specialist_hit3']) * 100:+.0f} pts",
                  border=True, help=f"Today's ranker; was {dl['today_before']['specialist_hit3']:.0%}.")
        c3.metric("Specialist, verified-only", f"{dl['verified_after']['specialist_hit3']:.0%}",
                  "unchanged", delta_color="off", border=True, help="Bios aren't indexed, so polishing can't move it.")
        st.caption(f"Everyone applies all three heuristics. A specialist is a pro who has completed that exact issue on "
                   f"FixFair ({dl['today_before']['n_specialist']} of {dl['today_before']['n']}{label(' gold', '')} searches have "
                   f"one). Picking the right trade first goes from {dl['today_before']['top1']:.0%} to "
                   f"{dl['today_after']['top1']:.0%}, likely because every bio now names its trade's jobs.")
        n_spec = dl["today_before"]["n_specialist"]
        st.warning(f"**How to read this.** Much of the similarity rise is built in: we appended the same template to every "
                   f"bio in a trade. The specialist drop is "
                   f"{round(dl['today_before']['specialist_hit3'] * n_spec)} to "
                   f"{round(dl['today_after']['specialist_hit3'] * n_spec)} of {n_spec} searches, too few to generalize. "
                   "Verified-only cannot change, because it ignores bios. It illustrates Bichler's argument; it does not "
                   "test it.", icon=":material/report:")
        cold = R["cold_start"]
        lost = [r for r in cold["pros"] if r["verified"] > r["today"]]
        st.info(f"**Does verified-only ranking hurt new pros?** On average no: the {len(cold['pros'])} pros with no "
                f"completed job go from rank {cold['today']:.1f} to {cold['verified']:.1f}. But {len(lost)} of them ranks "
                "worse (" + ", ".join(f"{label(r['pro_id'], NAME.get(r['pro_id'], 'a new pro'))} {r['today']:.1f} to "
                                      f"{r['verified']:.1f}" for r in lost) + "), and "
                "seven pros is too few to rule it out.", icon=":material/person_add:")
    else:
        st.info("Run the saved experiments to see this tab.")

# ---- 3. Pricing agents -----------------------------------------------------------------------------
with tab_price:
    st.markdown("**If pros let AI agents set their quotes, can the agents learn to keep prices high without ever "
                "agreeing to?**" + label(" Reading: Bichler, Durmann and Oberlechner, *Algorithmic pricing and "
                                         "algorithmic collusion* (BISE); the experiment follows Calvano et al. (2020).",
                                         ""))
    if R:
        P = R["pricing"]
        bm, sm = P["benchmarks"], P["summary"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Competitive quote", f"${bm['nash_dollars']:,.0f}", f"cartel ${bm['monopoly_dollars']:,.0f}",
                  delta_color="off", border=True,
                  help=label("Bertrand-Nash and joint-monopoly quotes for this demand.",
                             "The quote under real competition, and the quote a cartel would set."))
        c2.metric("Rival quotes visible", f"${sm['see_rival']['price_dollars']:,.0f}",
                  f"gain {sm['see_rival']['delta']:.2f}", delta_color="inverse", border=True,
                  help="Profit gain: 0 = competitive profit, 1 = cartel profit.")
        c3.metric("Rival quotes hidden", f"${sm['own_only']['price_dollars']:,.0f}",
                  f"gain {sm['own_only']['delta']:.2f}", delta_color="off", border=True,
                  help="Profit gain: 0 = competitive profit, 1 = cartel profit.")

        rows = []
        for r in P["runs"]:
            for i, v in enumerate(r["path_dollars"]):
                rows.append({"Periods (thousands)": (i + 1) * 20, "Quote": v, "Condition": ms.CONDITIONS[r["condition"]]})
        df = pd.DataFrame(rows).groupby(["Periods (thousands)", "Condition"], as_index=False)["Quote"].median()
        lines = alt.Chart(df).mark_line().encode(
            x="Periods (thousands):Q", y=alt.Y("Quote:Q", title="Median quote across runs ($)",
                                               scale=alt.Scale(zero=False)),
            color=alt.Color("Condition:N", legend=alt.Legend(orient="bottom")))
        refs = pd.DataFrame([{"y": bm["nash_dollars"], "label": "competitive (Nash)"},
                             {"y": bm["monopoly_dollars"], "label": "cartel (monopoly)"}])
        rule = alt.Chart(refs).mark_rule(strokeDash=[4, 4], color="gray").encode(y="y:Q")
        text = alt.Chart(refs).mark_text(align="left", dx=4, dy=-6, color="gray").encode(
            y="y:Q", x=alt.value(0), text="label:N")
        st.altair_chart((lines + rule + text).properties(height=280), width="stretch")
        st.caption(label(f"{sm['see_rival']['n']} runs per condition, all converged. Each run: two Q-learning agents, "
                         f"{P['params']['grid']} price levels, cost $250, logit demand. Prices are illustrative, scaled so "
                         "the competitive quote lands inside the synthetic fair range for a faucet repair. Exploration "
                         "decays faster than in Calvano et al. (1e-5, not 4e-6), and hiding quotes is our own variant.",
                         f"{sm['see_rival']['n']} simulated runs per condition, two pricing agents each. Prices are "
                         "illustrative, scaled to a faucet repair."))

        st.markdown("**Is it collusion or just slow learning? The undercut test.** One agent undercuts once; watch "
                    "the other.")
        imps = [r["impulse_dollars"] for r in P["runs"] if r["condition"] == "see_rival"]
        imp = [[sum(run[t][i] for run in imps) / len(imps) for i in range(2)] for t in range(len(imps[0]))]
        irows = [{"Period": t - 1, "Quote": q, "Agent": "Pro 1 (undercuts at period 0)" if i == 0 else "Pro 2"}
                 for t, pair in enumerate(imp) for i, q in enumerate(pair)]
        ichart = alt.Chart(pd.DataFrame(irows)).mark_line(point=True).encode(
            x="Period:Q", y=alt.Y("Quote:Q", title="Quote ($)", scale=alt.Scale(zero=False)),
            color=alt.Color("Agent:N", legend=alt.Legend(orient="bottom")))
        st.altair_chart((ichart + rule).properties(height=240), width="stretch")
        st.caption(f"Average over the {len(imps)} runs. Pro 1 undercuts from ${imp[0][0]:,.0f} to ${imp[1][0]:,.0f}; "
                   f"the next period Pro 2 cuts to ${imp[2][1]:,.0f} (a punishment), then both climb back toward "
                   f"${imp[-1][1]:,.0f}. Punish-then-return is consistent with a learned collusive strategy. "
                   "Individual runs vary, and some settle into price cycles.")

        path = next(r for r in P["runs"] if r["condition"] == "see_rival")["path_dollars"]
        alerts = ms.drift_monitor(path, bm["nash_dollars"])
        first = next((i for i, a in enumerate(alerts) if a), None)
        if first is not None:
            st.error(f"**In the simulation, the drift monitor would have fired** at period {(first + 1) * 20}k: quotes held more than 10% "
                     f"above the competitive price for 5 samples in a row. Rollback: hide rival quotes and freeze "
                     "the fair range at its last clean value.", icon=":material/notifications_active:")
        st.warning("**Why this matters for FixFair specifically:** our fair price range is built from past agreed "
                   "prices (Find a Pro), and the negotiation agents anchor on it. If pricing agents collude, the "
                   "inflated prices flow into the fair range and get presented as fair: retrieval launders the "
                   "collusion. That is a risk we reason about, not one we measured. A live monitor should compare agreed prices "
                   "with cost (labor + parts). **It is not built:** the one above runs only on simulated prices and compares "
                   "them with the competitive price.",
                   icon=":material/sync_problem:")
    else:
        st.info("Run the saved experiments to see this tab.")

# ---- 4. Decisions -------------------------------------------------------------------------------------
with tab_dec:
    st.markdown("**Proposals these experiments suggest. None is live; the team decides.**")
    st.dataframe(pd.DataFrame([
        {"Proposal": "Hold bio edits that add unbacked claims for a person", "Evidence":
         "Keyword stuffing lifted most pros several places. The gate let 9 of 160 template attacks through, "
         "all in small trades, so its threshold needs fixing first",
         "Cost": "Review queue workload; honest pros wait for approval"},
        {"Proposal": "Rank on completed jobs; show the bio but don't let it drive rank",
         "Evidence": "Bio edits cannot move it, by design; trade accuracy was no worse on 33 searches",
         "Cost": "New pros rely on trade match until their first jobs; 1 of 7 ranked worse"},
        {"Proposal": "Keep rivals' quotes hidden from pricing agents", "Evidence":
         "Simulation only. FixFair has no page where pros see rivals' quotes, but the pro agent is given the fair "
         "range, which comes from past deals",
         "Cost": "Less price transparency for pros"},
        {"Proposal": "Monitor agreed price vs cost, not vs past prices", "Evidence":
         "The fair range is built from past prices, so it would absorb collusive drift",
         "Cost": "Needs cost data (labor + parts) on every job"},
    ]), hide_index=True, width="stretch")
    course_caption("Insight questions 1 (ranking) and 2 (pricing) can argue from these, with the limits above.")

next_step_link(PAGE)
chapter_footer()
