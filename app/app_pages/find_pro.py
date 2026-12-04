"""Ch. 4 Find a Pro + Fair Price: live search with why-this-match, and a price range with cited comparables."""
import streamlit as st

from app.features.find_pro import price_range
from app.ui import demo_runs
from app.ui.components import (chapter_footer, comparables_table, current_job, interactions_row, load_all,
                               mark_visited, md, next_step_link, price_band_chart, pro_card,
                               require_released)

PAGE = "app_pages/find_pro.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()

st.title("Find a pro", icon=":material/travel_explore:")
with st.container(horizontal=True, gap="small"):
    st.badge("Ch. 4: retrieval and RAG", icon=":material/school:", color="primary")
    st.badge("Keyword search running; hybrid BM25 + embeddings with issue #3", icon=":material/construction:", color="gray")
st.caption("Type what you need and the matching pros come back from our data right away, each with the reason it "
           "matched. The price range on the right is built only from similar past Tucson jobs, and every one is cited.")
interactions_row([(2, "the search is prefilled from the job card"),
                  (3, "this search and this price range are the booking agent's tools")])

require_released(card)
left, right = st.columns([1.55, 1], gap="large")
with left:
    default_q = f"{card.issue.lower()}, {card.trade}, near {card.zip_code}"
    query = st.text_input("Search pros", default_q, key=f"pro_query_{card.job_id}",
                          help="Prefilled from the job card. Edit it and press Enter.")
    parsed = demo_runs.parse_query(query)
    if parsed:
        with st.container(horizontal=True, gap="small"):
            st.caption("Read as:")
            for k, v in parsed.items():
                st.badge(f"{k} = {v}", color="blue")
    results = demo_runs.keyword_search(query, pros, k=4)
    if not results:
        st.info("No pro matched those words. Try a trade or a fixture, for example 'dishwasher' or 'breaker'.",
                icon=":material/search_off:")
    for i, (p, why, score) in enumerate(results, 1):
        pro_card(p, why, rank=i, typical=p.hourly_rate * card.est_hours)
    st.caption(f"{len(results)} of {len(pros)} pros shown. 'Typical quote' is labor only: hourly rate times the "
               f"card's {card.est_hours:g} hours.")

with right:
    st.subheader("Fair price range", icon=":material/price_check:")
    pr = price_range(card, past)
    if pr is None:
        st.info("Not enough similar past jobs to give a range. FixFair says so instead of guessing.",
                icon=":material/info:")
    else:
        comps = [j for j in past if j.job_id in pr.comparables]
        with st.container(border=True):
            st.metric(f"For: {card.issue}", md(f"${pr.low:,.0f} to ${pr.high:,.0f}"),
                      help="Middle half (25th to 75th percentile) of similar past Tucson jobs.")
            st.caption(f"From {len(comps)} past {card.trade} jobs in Tucson")
            price_band_chart(pr.low, pr.high, comps)
            if card.est_hours >= 6 and pr.high < 1000:
                st.warning("This range looks too low for a job this size. The comparables mix small repairs with "
                           "full replacements. Logged as a failure case for the report; retrieval by issue, not "
                           "just trade, should fix it (issue #3).", icon=":material/bug_report:")
        with st.expander(f"Cited comparables ({len(comps)})", icon=":material/format_quote:", expanded=False):
            comparables_table(comps)
            st.caption("Every number above traces back to one of these rows in data/past_jobs.json.")

next_step_link(PAGE)
chapter_footer()
