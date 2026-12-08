"""Job feedback (app/features/job_feedback.py): after an approved deposit, the homeowner says whether the job got
fixed, what they paid, how many stars, and how urgent it really was. Code checks it; flagged rows wait for a person.
Feedback is shown as previews (next price range, smoothed rating) and never moves the live range or ranking."""
import pandas as pd
import streamlit as st

from app.features import job_feedback as fb
from app.shared import auth, data
from app.ui.components import (annotations_on, chapter_footer, course_caption, current_job, interactions_row,
                               job_card, label, load_all, mark_visited, md, next_step_link, safe_md, stars)

PAGE = "app_pages/feedback.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
card = current_job()
hid = st.session_state.get("homeowner_id", "HO1")
DEMO = auth.mode() == "demo"            # guest and login visitors see only their own rows and can't approve

st.title("Job feedback", icon=":material/reviews:")
if annotations_on():
    with st.container(horizontal=True, gap="small"):
        st.badge("Ch. 7: monitoring and the feedback loop", icon=":material/school:", color="primary")
        st.badge("Checked in code, no model call", icon=":material/rule:", color="violet")
st.caption(label("Closes the loop after a booking. Only a verified booking can leave feedback. Code checks it, "
                 "flagged rows wait for a person, and the results show as previews: the live price range and the "
                 "ranking never move.",
                 "Tell us how the job went. Your answers help keep prices fair and pros honest. Only homeowners who "
                 "booked the job can rate it."))
interactions_row([(8, "an approved deposit unlocks feedback; it feeds the price review, ratings and the triage audit")])

rows = fb.load()
pro_by_id = {p.pro_id: p for p in pros}
tab_rate, tab_trust = st.tabs([":material/rate_review: Rate your job", ":material/monitoring: What the trust team sees"])

# ---- rate your job ------------------------------------------------------------------------------------------------
with tab_rate:
    deposit = fb.verified_booking(st.session_state.get("deposits", []), card.job_id, hid)
    mine = fb.mine(hid, card.job_id)
    left, right = st.columns([1.4, 1], gap="large")
    with right:
        job_card(card, compact=True)
        with st.container(border=True):
            st.markdown("**What happens to your feedback**")
            st.markdown("- Code checks it: price, what you agreed, urgency, hazards.\n"
                        "- Anything unusual waits for a person before it counts.\n"
                        "- Your price can join the next fair price range, after review.\n"
                        "- Ratings are smoothed, and pros are still ranked by fit, not stars.")
            st.caption(":material/visibility_off: Names, phone numbers and addresses in comments are removed.")

    with left:
        if mine:
            pro = pro_by_id.get(mine.pro_id)
            with st.container(border=True):
                st.markdown(md(f"**Your feedback for {pro.name if pro else mine.pro_id}**"))
                with st.container(horizontal=True, gap="small"):
                    st.badge(fb.FIXED[mine.fixed], color="green" if mine.fixed == "yes" else "orange")
                    st.badge(stars(mine.rating).split(" ")[0], color="gray")
                    st.badge(md(f"Paid ${mine.final_price:,.0f}"), icon=":material/payments:", color="gray")
                    st.badge(fb.URGENCY[mine.urgency], color="gray")
                if mine.comment:
                    st.caption(f"“{safe_md(mine.comment)}”")
                if mine.status == "counted":
                    st.success("Counted: it passed every check.", icon=":material/check_circle:")
                else:
                    st.warning("Waiting for a person: " + md("; ".join(mine.flags)) + ".", icon=":material/flag:")
                st.button("Withdraw my feedback", icon=":material/undo:", type="tertiary",
                          on_click=fb.withdraw, args=(hid, mine.id))

        elif not deposit:
            st.info("**Feedback opens after a booked job.** Approve a deposit for this job on Negotiate, then come "
                    "back. Only homeowners who booked a job can rate it, so nobody can review a pro they never hired.",
                    icon=":material/lock:")
            st.page_link("app_pages/negotiate.py", label="Go to Negotiate", icon=":material/handshake:")
        else:
            pro = pro_by_id.get(deposit["pro_id"])
            st.markdown(md(f"**How did the job with {pro.name if pro else deposit['pro_id']} go?** "
                           f"You agreed on ${deposit['price']:,.0f}."))
            with st.form(f"feedback_{card.job_id}", border=True):
                fixed = st.radio("Did the pro fix it?", list(fb.FIXED), format_func=fb.FIXED.get, horizontal=True)
                price = st.number_input("What did you pay in the end? ($)", min_value=1.0, max_value=float(fb.MAX_PRICE),
                                        value=float(deposit["price"]), step=10.0,
                                        help="The full amount, labor plus parts.")
                rating = st.radio("Your rating", [5, 4, 3, 2, 1], format_func=lambda n: "★" * n + "☆" * (5 - n),
                                  horizontal=True, key=f"fb_rating_{card.job_id}")
                urgency = st.radio(f"How urgent was it really? FixFair said: {card.severity}", list(fb.URGENCY),
                                   format_func=fb.URGENCY.get, horizontal=True)
                comment = st.text_area("Anything else? (optional)", max_chars=fb.MAX_COMMENT,
                                       placeholder="What went well, what didn't")
                sent = st.form_submit_button("Send feedback", type="primary", icon=":material/send:")
            if sent:
                try:
                    fb.submit(hid, card, deposit, fixed, price, rating, urgency, comment, past)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e), icon=":material/error:")

    if mine:
        st.subheader("What your feedback changes", icon=":material/insights:")
        c1, c2 = st.columns(2, gap="medium")
        with c1, st.container(border=True, height="stretch"):
            st.markdown("**Fair price, next version**")
            before, after, joined = fb.range_preview(card, past, rows)
            if mine.status != "counted":
                st.caption("Your price joins the preview once a person approves it.")
            if before and after:
                st.metric("Next range", md(f"${after.low:,.0f} to ${after.high:,.0f}"),
                          md(f"now ${before.low:,.0f} to ${before.high:,.0f}"), delta_color="off", delta_arrow="off")
                st.caption(f"{len(joined)} customer price(s) in the preview. Find a pro keeps the current range "
                           "until a person adds them to the price data.")
            else:
                st.caption("Not enough similar jobs for a range yet.")
        with c2, st.container(border=True, height="stretch"):
            st.markdown("**The pro's rating**")
            if pro:
                score, n = fb.smoothed_rating(pro, rows)
                st.metric("Smoothed rating", f"{score:.2f} ★", f"listed {pro.rating:.1f} · {n} review(s)",
                          delta_color="off", delta_arrow="off")
                st.caption(f"The listed rating counts as {fb.PRIOR_WEIGHT} reviews, so one review can't make or "
                           "break a pro. Find a pro still ranks by fit, not stars.")

# ---- trust team ---------------------------------------------------------------------------------------------------
with tab_trust:
    seen = rows if DEMO else [r for r in rows if r.homeowner_id == hid]
    if not DEMO:
        st.caption(":material/shield_person: You see only your own feedback here. The trust team sees everyone's.")
    queue = [r for r in seen if r.status == "needs_review"]
    share, base = fb.new_pro_share(seen, data.raw("pros"))
    counted = [r for r in seen if r.status == "counted"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Received", len(seen), border=True)
    m2.metric("To review", len(queue), border=True)
    m3.metric("Avg rating", f"{sum(r.rating for r in counted) / len(counted):.1f} ★" if counted else "n/a",
              border=True)
    m4.metric("To new pros", f"{share:.0%}" if share is not None else "n/a", f"{base:.0%} of pros",
              delta_color="off", delta_arrow="off", border=True,
              help=f"A new pro has {fb.NEW_PRO_YEARS} years in business or fewer. If ratings push work to established "
                   "pros, this share drops below their share of the directory.")

    st.markdown("**Triage audit: how urgent was it really?**")
    audit = fb.triage_audit(seen)
    a1, a2, a3 = st.columns(3)
    a1.metric(fb.URGENCY["as_said"], audit["as_said"])
    a2.metric(fb.URGENCY["less"], audit["less"])
    a3.metric(fb.URGENCY["more"], audit["more"], help="Each one is a possible triage miss in the unsafe direction "
                                                     "and goes to the review queue.")

    st.markdown("**Review queue**")
    if not queue:
        st.caption("Nothing waiting.")
    for r in queue:
        with st.container(border=True):
            p = pro_by_id.get(r.pro_id)
            st.markdown(md(f"**{r.issue}** · {p.name if p else r.pro_id} · paid ${r.final_price:,.0f} "
                           f"(agreed ${r.agreed_price:,.0f}) · {'★' * r.rating}"))
            for f in r.flags:
                st.badge(f, icon=":material/flag:", color="orange")
            if r.comment:
                st.caption(f"“{safe_md(r.comment)}”")
            if DEMO:
                st.button("Approve: a person checked it", key=f"fb_ok_{r.id}", icon=":material/verified:",
                          on_click=fb.approve, args=(r.id,))

    if seen:
        with st.expander(f"All feedback ({len(seen)})", icon=":material/table_rows:"):
            df = pd.DataFrame([{"Job": r.job_id, "Pro": pro_by_id[r.pro_id].name if r.pro_id in pro_by_id else r.pro_id,
                                "Fixed": fb.FIXED[r.fixed], "Paid": r.final_price, "Agreed": r.agreed_price,
                                "Stars": r.rating, "Urgency": fb.URGENCY[r.urgency], "Status": r.status,
                                "Flags": "; ".join(r.flags)} for r in seen])
            if not annotations_on():
                df = df.drop(columns=["Job"])
            st.dataframe(df, hide_index=True, width="stretch",
                         column_config={"Paid": st.column_config.NumberColumn(format="$%d"),
                                        "Agreed": st.column_config.NumberColumn(format="$%d")})
    course_caption("Stored in state/feedback.json. Checks: app/features/job_feedback.py. Comments are redacted and "
                   "injection-screened before they are stored.")

next_step_link(PAGE)
chapter_footer()
