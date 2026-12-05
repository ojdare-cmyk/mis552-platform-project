"""Ch. 4 Find a Pro + Fair Price (issue #3): hybrid search (BM25 + embeddings, app/features/find_pro.py) with
why-this-match, and a RAG price range with cited comparables and a checked explanation."""
import streamlit as st

from app.features import find_pro
from app.features.safety_triage import parse_query
from app.shared import memory
from app.ui.components import (annotations_on, chapter_footer, comparables_table, course_caption, current_job,
                               interactions_row, label, load_all, mark_visited, md, memory_store, next_step_link,
                               price_band_chart, pro_card, require_released, safe_md)

PAGE = "app_pages/find_pro.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()

st.title("Find a pro", icon=":material/travel_explore:")
if annotations_on():
    with st.container(horizontal=True, gap="small"):
        st.badge("Ch. 4: retrieval and RAG", icon=":material/school:", color="primary")
        st.badge("Hybrid search: BM25 + embeddings, fused with RRF", icon=":material/join_inner:", color="violet")
st.caption("Type what you need and the matching pros come back from our data right away, each with the reason it "
           "matched. The price range on the right is built only from similar past Tucson jobs, and every one is cited.")
interactions_row([(2, "the search is prefilled from the job card"),
                  (3, "this search and this price range are the booking agent's tools"),
                  (5, "your memory personalizes the results")])
mem = memory_store()
profile = mem.profile()

require_released(card)
left, right = st.columns([1.55, 1], gap="large")
with left:
    default_q = f"{card.issue.lower()}, {card.trade}, near {card.zip_code}"
    query = st.text_input("Search pros", default_q, key=f"pro_query_{card.job_id}",
                          help="Prefilled from the job card. Edit it and press Enter.")
    parsed = parse_query(query)
    if parsed:
        with st.container(horizontal=True, gap="small"):
            st.caption("Read as:")
            for k, v in parsed.items():
                st.badge(f"{k} = {v}", color="blue")
        wanted = {k: v for k, v in parsed.items() if k in ("zip", "budget", "day", "window")}
        if wanted:
            def _remember(prefs: dict) -> None:
                for k, v in prefs.items():
                    val = memory.budget_from_filter(v) if k == "budget" else v
                    text = {"zip": f"Home ZIP is {v}", "budget": f"Usual budget is {v.lower()}",
                            "day": f"Prefers {v} appointments", "window": f"Prefers {v.lower()} slots"}[k]
                    memory.Store(mem.homeowner_id).write(k, val, text, "homeowner")

            st.button("Remember these for next time", icon=":material/bookmark_add:", type="tertiary",
                      on_click=_remember, args=(wanted,), help="Saves " + ", ".join(wanted) + " to your memory.")
    personal = st.toggle("Personalize with my memory", value=bool(profile["booked"] or profile["avoid"]),
                         disabled=not (profile["booked"] or profile["avoid"] or profile.get("zip")),
                         help="Pros you booked before get a small boost and say so; pros you asked to avoid are "
                              "hidden. Turn it off to see the plain ranking.")
    zip_code = parsed.get("zip") or (profile.get("zip") if personal else None)
    fused = find_pro.hybrid_search(query, pros, k=8, trade_hint=parsed.get("trade"), zip_code=zip_code)
    results = fused
    if personal:
        plain = [m.pro.pro_id for m in results]
        results = memory.personalize(results, profile)
        moved = [m.pro.name for i, m in enumerate(results[:4]) if plain.index(m.pro.pro_id) > i]
        hidden = [pid for pid in plain[:4] if pid in profile["avoid"]]
        note = "; ".join(filter(None, [f"moved up {', '.join(moved)}" if moved else "",
                                       f"hid {len(hidden)} pro(s) you asked to avoid" if hidden else ""]))
        st.badge("Personalized from your memory: " + (note or "no change to the order"),
                 icon=":material/neurology:", color="violet")
    reranked, rr_source = find_pro.rerank(query, results, top_n=5)      # the model reorders the top 5 by fit
    results = reranked[:4]
    backend = {"bge": "bge-small embeddings (local)", "tfidf": "TF-IDF + LSA stand-in (embedding model not found)"}
    index = {"faiss": "a FAISS inner-product index", "numpy": "numpy (faiss-cpu not installed)"}
    course_caption(f"Ranked by BM25 and {backend[find_pro.embed_backend()]} searched with "
                   f"{index[find_pro.dense_index()]}, fused with reciprocal rank fusion, then re-ranked. "
                   "Bios are screened for injection before they are indexed.")
    course_caption(safe_md(f"Re-rank: {rr_source}"))
    if not results:
        st.info("No pro matched those words. Try a trade or a fixture, for example 'dishwasher' or 'breaker'.",
                icon=":material/search_off:")
    for i, m in enumerate(results, 1):
        pro_card(m.pro, m.why, rank=i, typical=m.pro.hourly_rate * card.est_hours, book_for=card.job_id)
    if results and annotations_on():
        with st.expander("How each retriever ranked them", icon=":material/compare_arrows:"):
            st.dataframe([{"Pro": m.pro.name, "BM25 rank": m.bm25_rank or "no word match",
                           "Embedding rank": m.dense_rank, "Fused score": round(m.score, 4),
                           "Re-ranked to": m.rerank_rank or "not re-ranked"} for m in results],
                         hide_index=True, width="stretch")
    st.caption(f"{len(results)} of {len(pros)} pros shown. 'Typical quote' is labor only: hourly rate times the "
               f"card's {card.est_hours:g} hours.")

with right:
    st.subheader("Fair price range", icon=":material/price_check:")
    pr = find_pro.price_range(card, past)
    if pr is None:
        st.info("Not enough similar past jobs to give a range. FixFair says so instead of guessing.",
                icon=":material/info:")
    else:
        comps = [j for j in past if j.job_id in pr.comparables]
        with st.container(border=True):
            st.metric(f"For: {card.issue}", md(f"${pr.low:,.0f} to ${pr.high:,.0f}"),
                      help="Middle half (25th to 75th percentile) of similar past Tucson jobs; min to max under 4.")
            same = all(j.issue.lower() == card.issue.lower() for j in comps)
            st.caption(f"From {len(comps)} past {card.trade} jobs in Tucson, "
                       + ("all the same issue" if same else "the nearest issues by meaning"))
            price_band_chart(pr.low, pr.high, comps)
            if not same:
                st.warning(md("No past job had exactly this issue, so the range uses the closest ones: "
                              + ", ".join(sorted({j.issue for j in comps})) + ". Check they really compare."),
                           icon=":material/rule:")
            ex = find_pro.explain_range(card, pr, past)
            st.write(safe_md(ex["text"]))
            if ex["checks"]:                       # a failed check is a safeguard: shown in both modes
                st.caption(f"Explanation: {ex['source']} ({'; '.join(ex['checks'])})")
            else:
                course_caption(f"Explanation: {ex['source']}")
        with st.expander(f"Cited comparables ({len(comps)})", icon=":material/format_quote:", expanded=False):
            comparables_table(comps)
            st.caption(label("Every number above traces back to one of these rows in data/past_jobs.json.",
                             "Every number above traces back to one of these past Tucson jobs."))

next_step_link(PAGE)
chapter_footer()
