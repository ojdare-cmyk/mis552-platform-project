"""Reusable FixFair UI pieces. Native Streamlit only (no custom CSS), so light and dark both work.
Pages follow the "Course annotations" switch through annotations_on(), course_caption() and label().

Every page uses the same header, the same job card and the same pro card, so the six feature
owners' work looks like one product (brief section 7: "one design language").
"""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from app.shared import data
from app.shared.schemas import JobCard, PastJob, Pro

TRADE_ICON = {
    "plumbing": ":material/plumbing:",
    "electrical": ":material/electrical_services:",
    "hvac": ":material/mode_fan:",
    "appliance": ":material/kitchen:",
    "handyman": ":material/handyman:",
    "roofing": ":material/roofing:",
}
SEV_COLOR = {"emergency": "red", "urgent": "orange", "routine": "blue", "diy_safe": "green"}

# The demo path, in the order the presentation walks it. (page file, short title, chapter, icon)
STEPS = [
    ("app_pages/snap_scope.py", "Snap & scope", "Ch. 2", ":material/add_a_photo:"),
    ("app_pages/safety.py", "Safety check", "Ch. 3", ":material/health_and_safety:"),
    ("app_pages/find_pro.py", "Find a pro", "Ch. 4", ":material/travel_explore:"),
    ("app_pages/booking.py", "Booking agent", "Ch. 5", ":material/smart_toy:"),
    ("app_pages/negotiate.py", "Negotiate", "Ch. 6", ":material/handshake:"),
    ("app_pages/governance.py", "Trust & governance", "Ch. 7", ":material/policy:"),
    ("app_pages/market.py", "Market integrity", "Ch. 7+", ":material/balance:"),
    ("app_pages/outside_agents.py", "Outside agents", "MCP", ":material/hub:"),
    ("app_pages/feedback.py", "Job feedback", "Ch. 7+", ":material/reviews:"),
]

# Cross-component interactions (README section 3). Numbered once, shown as badges where they fire.
INTERACTIONS = {
    1: "Snap & Scope job card > Safety judge > only passing cards go live",
    2: "Job card fields > search query > Find a Pro results",
    3: "Find a Pro search and Fair Price range > tools inside the Booking Agent",
    4: "Fair price range > negotiation anchor; agreed terms > license check before deposit",
    5: "Booking hold and approved deposit > homeowner memory > personalized search and negotiation limit",
    6: "Booking agent proposes a memory > homeowner confirms > used in the next session",
    7: "Outside agent (MCP) > Find a Pro, Fair Price and license tools > hold request > homeowner approval > memory",
    8: "Approved deposit > job feedback > code checks > review queue, price preview, smoothed rating, triage audit",
}


# ---- course annotations ------------------------------------------------------------------------
# The sidebar switch "Course annotations" (on by default). On: chapter badges, interaction badges and technical
# notes stay visible for grading, as today. Off: the same pages read like a product, for the pitch. Safeguards
# (redaction notices, judge verdicts, refusals, approval gates) show in both modes.
ANNOTATIONS_KEY = "course_annotations"


def annotations_on() -> bool:
    return bool(st.session_state.get(ANNOTATIONS_KEY, True))


def course_caption(text: str) -> None:
    """A caption only graders need (chapter, technique, issue numbers). Hidden when annotations are off."""
    if annotations_on():
        st.caption(text)


def label(course_text: str, product_text: str) -> str:
    """Pick the wording for the current mode: course_text when annotations are on, product_text when off."""
    return course_text if annotations_on() else product_text


def md(text: str) -> str:
    """Escape dollar signs so Streamlit markdown does not read "$300 to $400" as LaTeX math."""
    return str(text).replace("$", "\\$")


def clean(text) -> str:
    """Model output or user-written text, made safe to render as markdown: no images, links, HTML or URLs
    (governance.sanitize_markdown). Use it on every value a model, a pro or an outside agent wrote."""
    from app.shared.governance import sanitize_markdown

    return sanitize_markdown(text)[0]


def safe_md(text) -> str:
    return md(clean(text))


@st.cache_data
def load_all():
    return data.sample_jobs(), data.pros(), data.past_jobs()


def all_jobs() -> list[JobCard]:
    """Recorded sample jobs plus any card the user scoped on the Snap & scope page this session."""
    jobs, _, _ = load_all()
    return jobs + list(st.session_state.get("custom_cards", {}).values())


def current_job() -> JobCard:
    jobs = all_jobs()
    jid = st.session_state.get("job_id", jobs[0].job_id)
    return next((j for j in jobs if j.job_id == jid), jobs[0])


def mark_visited(page: str) -> None:
    st.session_state.setdefault("visited", set()).add(page)


def page_header(title: str, chapter: str, icon: str, pitch: str, owner_issue: int | None = None,
                status: str = "cached") -> None:
    """Title, chapter badge and a one-line explanation of what this page proves."""
    st.title(title, icon=icon)
    if not annotations_on():
        st.caption(pitch)
        return
    with st.container(horizontal=True, gap="small"):
        st.badge(chapter, icon=":material/school:", color="primary")
        if status == "placeholder":
            st.badge(f"UI placeholder until issue #{owner_issue}", icon=":material/construction:", color="gray",
                     help="The screen is final; the logic behind it is a cached stand-in until the owner ships it.")
        elif status == "working":
            st.badge("Working in cached mode", icon=":material/check_circle:", color="green")
        if owner_issue and status != "placeholder":
            st.badge(f"Owner: GitHub issue #{owner_issue}", icon=":material/link:", color="gray")
    st.caption(pitch)


def interactions_row(items: list[tuple[int, str]]) -> None:
    """Row of interaction badges with their plain-language meaning. Hidden when annotations are off."""
    if not annotations_on():
        return
    with st.container(horizontal=True, gap="small"):
        for n, label in items:
            st.badge(f"Interaction {n}: {label}", icon=":material/hub:", color="violet", help=INTERACTIONS[n])


def require_released(card: JobCard) -> None:
    """Interaction 1: a card the safety judge held back goes no further until a person releases it. Stops the page."""
    from app.features.safety_triage import triage

    released = st.session_state.setdefault("released", {})
    r = triage(card)
    seen = (r.label, r.judge_reason)              # a new verdict needs a new release
    if r.passed_judge or released.get(card.job_id) == seen:
        return
    st.warning(f"**Held back by the safety judge.** {safe_md(r.judge_reason)} A person has to review this card before any pro "
               "sees it.", icon=":material/gpp_bad:")

    def _release() -> None:
        st.session_state.released[card.job_id] = seen

    st.button("I reviewed this card: release it", icon=":material/verified_user:", on_click=_release)
    st.stop()


def job_card(card: JobCard, live: bool | None = None, compact: bool = False) -> None:
    """The structured job card from Snap & Scope. Cards, not JSON."""
    with st.container(border=True):
        st.markdown(f"### {TRADE_ICON.get(card.trade, ':material/build:')} {safe_md(card.issue)}")
        st.caption(f"“{safe_md(card.description)}”")
        with st.container(horizontal=True, gap="small"):
            st.badge(card.trade.capitalize(), icon=":material/build:", color="gray")
            st.badge(card.severity.capitalize(), color=SEV_COLOR.get(card.severity, "gray"))
            st.badge(f"ZIP {card.zip_code}", icon=":material/location_on:", color="gray")
            for f in card.safety_flags:
                st.badge(f"Safety flag: {f}", icon=":material/warning:", color="red")
            if live is True:
                st.badge("Live: passed the safety judge", icon=":material/verified:", color="green")
            elif live is False:
                st.badge("Held back by the safety judge", icon=":material/gpp_bad:", color="red")
        if not compact:
            c1, c2, c3 = st.columns(3)
            c1.metric("Estimated time", f"{card.est_hours:g} h")
            c2.metric("Parts", len(card.parts), help=", ".join(card.parts) or "none")
            if annotations_on():
                c3.metric("Job ID", card.job_id)
            else:
                c3.metric("Urgency", card.severity.replace("_", " ").capitalize())
            if card.parts:
                st.caption("Parts: " + ", ".join(card.parts))


def initials(name: str) -> str:
    words = [w for w in name.replace(".", "").split() if w.lower() not in {"co", "llc", "inc"}]
    return "".join(w[0] for w in words[:2]).upper()


def stars(rating: float) -> str:
    """4.6 -> '★★★★★ 4.6' (rounded to the nearest whole star, with the number for precision)."""
    full = int(round(rating))
    return "★" * full + "☆" * (5 - full) + f" {rating:.1f}"


def pick_pro(job_id: str, pro_id: str) -> None:
    """'Book this pro' callback: remember the homeowner's pick and keep following this job. It runs before the rerun,
    like Snap & scope's follow buttons, so the sidebar picker keeps the job when the button then switches page
    (set inside the click instead, the picker fell back to the first job)."""
    st.session_state.setdefault("picked_pro", {})[job_id] = pro_id
    st.session_state.job_id = job_id


def pro_card(pro: Pro, why: str, rank: int | None = None, flagged: str | None = None,
             typical: float | None = None, book_for: str | None = None) -> None:
    """A pro with rating, rate, license badge and a grounded 'why this match' line. book_for=job_id adds a
    'Book this pro' button that opens the booking page with this pro noted as the homeowner's pick."""
    with st.container(border=True):
        left, mid, right = st.columns([0.9, 5, 1.6], vertical_alignment="center")
        with left:
            st.markdown(f"## {initials(pro.name)}")
        with mid:
            title = f"**{pro.name}**" + (f"  ·  #{rank}" if rank else "")
            st.markdown(title)
            meta = f"{stars(pro.rating)}  ·  ${pro.hourly_rate:,.0f}/hr  ·  ZIP {pro.zip_code}"
            st.caption(md(meta + (f"  ·  {pro.pro_id}" if annotations_on() else "")))
            with st.container(horizontal=True, gap="small"):
                if pro.licensed_roc:
                    st.badge("ROC licensed", icon=":material/verified:", color="green")
                else:
                    st.badge("No ROC license: jobs under $1,000 only", icon=":material/warning:", color="orange")
                if flagged:
                    st.badge(flagged, icon=":material/shield:", color="red")
        with right:
            if typical:
                st.metric("Typical quote", f"${typical:,.0f}")
            if book_for:
                if st.button("Book", key=f"book_{book_for}_{pro.pro_id}", type="primary", width="stretch",
                             icon=":material/event_available:", help=f"Book {pro.name} with the booking agent",
                             on_click=pick_pro, args=(book_for, pro.pro_id)):
                    st.switch_page("app_pages/booking.py")
        st.caption(md(f":material/lightbulb: **Why this match:** {clean(why)}"))


def price_band_chart(low: float, high: float, comps: list[PastJob]) -> None:
    """Fair price range as a band with every cited comparable plotted on it."""
    if not comps:
        return
    df = pd.DataFrame([{"Job": j.job_id, "Issue": j.issue, "ZIP": j.zip_code, "Price": j.final_price,
                        "Inside range": "Inside range" if low <= j.final_price <= high else "Outside range"} for j in comps])
    lo_x = min(df.Price.min(), low) * 0.9
    hi_x = max(df.Price.max(), high) * 1.05
    band = alt.Chart(pd.DataFrame({"low": [low], "high": [high]})).mark_rect(opacity=0.18, cornerRadius=6).encode(
        x=alt.X("low:Q", scale=alt.Scale(domain=[lo_x, hi_x]), title="Final price of a past Tucson job ($)"),
        x2="high:Q")
    med = alt.Chart(pd.DataFrame({"m": [df.Price.median()]})).mark_rule(strokeDash=[4, 3], size=2).encode(x="m:Q")
    pts = alt.Chart(df).mark_circle(size=170, opacity=0.9).encode(
        x="Price:Q",
        y=alt.Y("Job:N", title=None, sort="x"),
        color=alt.Color("Inside range:N", legend=alt.Legend(title=None, orient="bottom")),
        tooltip=["Job", "Issue", "ZIP", alt.Tooltip("Price:Q", format="$,.0f")],
    )
    st.altair_chart((band + med + pts).properties(height=max(160, 38 * len(df))), width="stretch")


def comparables_table(comps: list[PastJob]) -> None:
    df = pd.DataFrame([{"Citation": f"[{j.job_id}]", "Issue": j.issue, "ZIP": j.zip_code, "Final price": j.final_price}
                       for j in comps])
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={"Final price": st.column_config.NumberColumn(format="$%d")})


def args_line(args: dict) -> str:
    return "  ·  ".join(f"{k} = **{v}**" for k, v in args.items())


def next_step_link(current_file: str) -> None:
    """Footer link to the next page on the guided demo path."""
    files = [s[0] for s in STEPS]
    if current_file in files:
        i = files.index(current_file)
        if i + 1 < len(STEPS):
            f, t, ch, ic = STEPS[i + 1]
            st.space("small")
            st.page_link(f, label=label(f"Next on the demo path: {t} ({ch})", f"Next: {t}"),
                         icon=":material/arrow_forward:")
        else:
            st.page_link("app_pages/home.py", label="Back to the start", icon=":material/home:")


def chapter_footer() -> None:
    st.caption(label("Synthetic data, mock tools, no real bookings, messages or payments. MIS 552 Group 1.",
                     "Demo data only: no real bookings, messages or payments."))


# ---- homeowner memory (app/shared/memory.py) -------------------------------------------------
def memory_store():
    from app.shared import memory

    return memory.Store(st.session_state.get("homeowner_id", "HO1"))


def memory_panel() -> None:
    """Sidebar popover: see, confirm, delete, pause or clear what FixFair remembers."""
    from app.shared import memory

    mem = memory_store()
    pend = mem.pending()
    label = f"What FixFair remembers ({len(mem.active())})" + (f" · {len(pend)} to confirm" if pend else "")
    with st.popover(label, icon=":material/neurology:", width="stretch"):
        st.caption("Shared by Find a pro, the booking agent and Negotiate. Only your own clicks and verified "
                   "events (a hold, a deposit you approved) are saved directly; agent suggestions wait for you.")
        for i in pend:
            with st.container(border=True):
                st.markdown(md(f":material/help: **{clean(i.text)}**"))
                st.caption(f"Suggested by the {i.source}")
                c1, c2 = st.columns(2)
                c1.button("Keep", key=f"mem_ok_{i.id}", icon=":material/check:", type="primary",
                          on_click=mem.confirm, args=(i.id,), width="stretch")
                c2.button("Discard", key=f"mem_no_{i.id}", icon=":material/close:", on_click=mem.forget,
                          args=(i.id,), width="stretch")
        if mem.paused:
            st.info("Memory is paused: nothing is read or saved.", icon=":material/pause_circle:")
        for i in mem.active():
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            icon = ":material/history:" if i.key in memory.HISTORY_KEYS else ":material/tune:"
            c1.markdown(md(f"{icon} {clean(i.text)}"))
            c2.button("", key=f"mem_del_{i.id}", icon=":material/delete:", help="Forget this", on_click=mem.forget,
                      args=(i.id,), type="tertiary")
        if not mem.active() and not mem.paused:
            st.caption("Nothing remembered yet.")
        st.toggle("Pause memory", value=mem.paused, key=f"mem_pause_{mem.homeowner_id}",
                  on_change=lambda: mem.set_paused(st.session_state[f"mem_pause_{mem.homeowner_id}"]))
        c1, c2 = st.columns(2)
        c1.button("Forget everything", icon=":material/delete_sweep:", on_click=mem.clear, width="stretch")
        c2.button("Reset demo", icon=":material/restart_alt:", on_click=mem.reset, width="stretch",
                  help="Back to the demo homeowner's starting memory.")
