"""Ch. 2 Snap & Scope: photo plus one sentence > structured job card, with a fallback for hard inputs."""
import streamlit as st

from app.features import snap_scope
from app.shared.governance import redact
from app.ui import demo_runs
from app.ui.components import (TRADE_ICON, chapter_footer, current_job, job_card, load_all, mark_visited,
                               next_step_link)

PAGE = "app_pages/snap_scope.py"
mark_visited(PAGE)
jobs, pros, past = load_all()


def _follow(job_id: str) -> None:
    """Callback, so it runs before the sidebar selectbox (same key) is drawn."""
    st.session_state.job_id = job_id


st.title("Snap & scope", icon=":material/add_a_photo:")
with st.container(horizontal=True, gap="small"):
    st.badge("Ch. 2: multimodal generation", icon=":material/school:", color="primary")
    st.badge("UI placeholder until issue #2", icon=":material/construction:", color="gray",
             help="The vision call is a stub. In cached mode the app replays the nearest recorded job card.")
    st.badge("Feeds interaction 1 and 2", icon=":material/output:", color="violet")
st.caption("A homeowner snaps what is broken and writes one sentence. A vision model returns a structured job card: "
           "trade, issue, severity, hours, parts, safety flags. A pro can quote from it without a site visit.")

mode = st.segmented_control("Start from", ["A recorded sample", "My own photo and sentence"],
                            default="A recorded sample", key="snap_mode")

if mode == "My own photo and sentence":
    left, right = st.columns([1, 1.3], gap="large")
    with left:
        photo = st.file_uploader("Photo of the problem", type=["jpg", "jpeg", "png"],
                                 help="Synthetic or your own test photos only. Nothing leaves this machine in cached mode.")
        sentence = st.text_input("One sentence about it", "Water under my kitchen sink, drips all night",
                                 max_chars=200)
        zip_code = st.text_input("ZIP code", "85719", max_chars=5)
        blurry = st.toggle("Simulate a blurry or too-close photo", value=False,
                           help="Shows the fallback the brief asks for on hard inputs.")
        if photo:
            st.image(photo, caption="Your upload (stays local)", width="stretch")
        else:
            with st.container(border=True, height=180, horizontal_alignment="center", vertical_alignment="center"):
                st.markdown("# :material/add_a_photo:")
                st.caption("No photo yet. The sentence alone still works.")
    with right:
        clean = redact(sentence)
        if clean != sentence:
            st.badge("Personal details redacted before the model call", icon=":material/visibility_off:", color="green")
        result, source = None, ""
        try:
            result = snap_scope.scope(photo.getvalue() if photo else None, clean, zip_code)
            source = "live model"
        except NotImplementedError:
            match, score = demo_runs.nearest_recorded_card(clean, jobs)
            result, source = match, f"cached replay, nearest recorded card ({score:.0%} word overlap)"
        if blurry:
            with st.container(border=True):
                st.markdown("### :material/center_focus_weak: Can you step back a little?")
                st.write("The photo is too close or too blurry to tell the trade. Please take one wider shot that shows "
                         "the whole fixture and what is around it.")
                with st.container(horizontal=True, gap="small"):
                    st.badge("needs_wider_shot = true", icon=":material/flag:", color="orange")
                    st.badge("Fallback path, no guess made", icon=":material/rule:", color="gray")
        elif result is None:
            st.warning("No recorded card is close to that sentence. In live mode the model would answer, "
                       "or say unknown rather than guess.", icon=":material/help:")
        else:
            st.caption(f"Source: {source}")
            job_card(result)
            if st.button("Follow this job through the demo", icon=":material/arrow_forward:", type="primary",
                         on_click=_follow, args=(result.job_id,)):
                st.switch_page("app_pages/safety.py")
else:
    st.caption("Pick a recorded request. These are the synthetic sample jobs in data/sample_jobs.json.")
    cols = st.columns(3)
    for i, j in enumerate(jobs):
        with cols[i % 3].container(border=True, height="stretch"):
            st.markdown(f"**{TRADE_ICON.get(j.trade, ':material/build:')} {j.issue}**")
            st.caption(f"“{j.description}”")
            with st.container(horizontal=True, gap="small"):
                st.badge(j.severity.capitalize(), color={"emergency": "red", "urgent": "orange"}.get(j.severity, "blue"))
                st.badge(f"ZIP {j.zip_code}", color="gray")
                if j.job_id == st.session_state.job_id:
                    st.badge("Following", icon=":material/my_location:", color="primary")
            st.button("Follow this one", key=f"follow_{j.job_id}", icon=":material/my_location:",
                      disabled=j.job_id == st.session_state.job_id, on_click=_follow, args=(j.job_id,))

    card = current_job()
    st.subheader("The job card the model returns", icon=":material/assignment:")
    left, right = st.columns([1, 2], gap="large")
    with left:
        with st.container(border=True, height=260, horizontal_alignment="center", vertical_alignment="center"):
            st.markdown(f"# {TRADE_ICON.get(card.trade, ':material/build:')}")
            st.caption("Photo slot. Generated sample photos (SD-Turbo) arrive with issue #7.")
    with right:
        job_card(card)
    with st.expander("What the model is asked for (structured output)", icon=":material/data_object:"):
        st.dataframe(
            [{"Field": "trade", "Type": "one of plumbing, electrical, hvac, appliance, handyman, roofing, unknown"},
             {"Field": "issue", "Type": "short text"},
             {"Field": "severity", "Type": "emergency, urgent or routine"},
             {"Field": "est_hours", "Type": "number, 0.25 to 40"},
             {"Field": "parts", "Type": "list of parts"},
             {"Field": "safety_flags", "Type": "list, e.g. gas, sparking"},
             {"Field": "needs_wider_shot", "Type": "true when the photo is too unclear to judge"}],
            hide_index=True, width="stretch")
        st.caption("Schema lives in app/shared/schemas.py (JobCard). Draft field list for the issue #2 owner.")

next_step_link(PAGE)
chapter_footer()
