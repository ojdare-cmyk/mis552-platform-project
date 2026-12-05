"""Ch. 2 Snap & Scope: photo plus one sentence > structured job card, with a fallback for hard inputs."""
import io
import os

import streamlit as st
from PIL import Image, ImageFilter

from app.features import snap_scope
from app.shared.data import gold_jobs, photo_path
from app.shared.governance import redact
from app.ui.components import (SEV_COLOR, TRADE_ICON, annotations_on, chapter_footer, course_caption, current_job,
                               job_card, label, load_all, mark_visited, next_step_link, safe_md)

PAGE = "app_pages/snap_scope.py"
mark_visited(PAGE)
jobs, pros, past = load_all()
LIVE = bool(os.environ.get("OPENAI_API_KEY"))
TEST_PHOTOS = {g["id"]: g for g in gold_jobs() if g.get("photo")}


def _follow(job_id: str) -> None:
    """Callback, so it runs before the sidebar selectbox (same key) is drawn."""
    st.session_state.job_id = job_id


def _follow_new(card) -> None:
    st.session_state.custom_cards[card.job_id] = card
    st.session_state.job_id = card.job_id


def _blur(photo_bytes: bytes) -> bytes:
    """Really blur the photo, so the fallback below is the real quality gate, not a canned message."""
    img = Image.open(io.BytesIO(photo_bytes)).convert("RGB").filter(ImageFilter.GaussianBlur(10))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def _scope_cached(photo_bytes, sentence, zip_code, live):  # live in the key: a new key re-runs the model
    return snap_scope.scope(photo_bytes, sentence, zip_code)


st.title("Snap & scope", icon=":material/add_a_photo:")
if annotations_on():
    with st.container(horizontal=True, gap="small"):
        st.badge("Ch. 2: multimodal generation", icon=":material/school:", color="primary")
        if LIVE:
            st.badge(f"Live: {snap_scope.MODEL} vision, structured output", icon=":material/bolt:", color="orange")
        else:
            st.badge("No key: recorded runs, then offline keyword rules", icon=":material/cloud_off:", color="gray",
                     help="Recorded live runs in cache/snap_scope.json replay first. Anything not recorded is scoped by "
                          "the keyword baseline in app/features/snap_scope.py, and the card says so.")
        st.badge("Feeds interaction 1 and 2", icon=":material/output:", color="violet")
st.caption(label("A homeowner snaps what is broken and writes one sentence. A vision model returns a structured job card: "
                 "trade, issue, severity, hours, parts, safety flags. A pro can quote from it without a site visit.",
                 "Snap what is broken and write one sentence. FixFair turns it into a job card a pro can quote from "
                 "without a site visit."))

mode = st.segmented_control("Start from", ["A recorded sample", "My own photo and sentence"],
                            default="A recorded sample", key="snap_mode")

if mode == "My own photo and sentence":
    left, right = st.columns([1, 1.3], gap="large")
    with left:
        src = st.radio("Photo", ["A test photo", "Take a photo", "Upload my own", "No photo"], horizontal=True, key="snap_photo_src",
                       help=label("Test photos are the synthetic SD-Turbo photos in data/photos, with gold labels in "
                                  "tests/gold_jobs.json.", "Sample photos made for this demo."))
        photo_bytes, default_sentence, default_zip = None, "Water under my kitchen sink, drips all night", "85719"
        if src == "A test photo":
            gid = st.selectbox("Test photo", list(TEST_PHOTOS), key="snap_test_photo",
                               format_func=lambda g: label(f"{g} · {TEST_PHOTOS[g]['why_hard']}",
                                                           TEST_PHOTOS[g]["why_hard"]))
            photo_bytes = photo_path(gid).read_bytes()
            default_sentence, default_zip = TEST_PHOTOS[gid]["sentence"], TEST_PHOTOS[gid]["zip_code"]
        elif src == "Take a photo":
            # the browser only allows the camera on https or localhost
            shot = st.camera_input("Tap to take a photo of the problem",
                                   help="Uses your phone or laptop camera. Re-encoded before any model call, "
                                        "which drops EXIF data such as GPS location.")
            photo_bytes = shot.getvalue() if shot else None
        elif src == "Upload my own":
            up = st.file_uploader("Photo of the problem", type=["jpg", "jpeg", "png"],
                                  help="Synthetic or your own test photos only. It is re-encoded before any model "
                                       "call, which drops EXIF data such as GPS location.")
            photo_bytes = up.getvalue() if up else None
        tag = st.session_state.get("snap_test_photo", "") if src == "A test photo" else src
        sentence = st.text_input("One sentence about it", default_sentence, max_chars=200, key=f"snap_sentence_{tag}")
        zip_code = st.text_input("ZIP code", default_zip, max_chars=5, key=f"snap_zip_{tag}")
        # check the file opens before anything decodes it; scope() then returns the retake card for one that doesn't
        opens = bool(photo_bytes) and snap_scope.photo_quality(photo_bytes)["size"] != (0, 0)
        blurry = st.toggle("Blur the photo first", value=False, disabled=not opens,
                           help="Blurs the real photo so you can watch the quality gate catch it.")
        if opens and blurry:
            photo_bytes = _blur(photo_bytes)
        if photo_bytes and not opens:
            st.warning("That file could not be opened as a photo.", icon=":material/broken_image:")
        elif photo_bytes:
            st.image(photo_bytes, caption="Stays on this machine unless live mode is on", width="stretch")
        else:
            with st.container(border=True, height=180, horizontal_alignment="center", vertical_alignment="center"):
                st.markdown("# :material/add_a_photo:")
                st.caption("No photo yet. The sentence alone still works.")
    with right:
        clean = redact(sentence)
        if clean != sentence:
            st.badge("Personal details redacted before the model call", icon=":material/visibility_off:", color="green")
        with st.spinner("Scoping the job..."):
            card = _scope_cached(photo_bytes, sentence, zip_code, LIVE)
        course_caption(f"Source: {card.source}")
        if card.needs_wider_shot:
            with st.container(border=True):
                st.markdown("### :material/center_focus_weak: Can you send a clearer photo?")
                st.write(safe_md(card.retake_reason))
                with st.container(horizontal=True, gap="small"):
                    st.badge(label("needs_wider_shot = true", "Needs a clearer photo"), icon=":material/flag:",
                             color="orange")
                    st.badge(label("Fallback path: card is not sent to pros yet", "Not sent to pros yet"),
                             icon=":material/rule:", color="gray")
            with st.expander("Best guess so far (not sent to pros)", icon=":material/help:"):
                st.write(safe_md(f"{card.issue} · {card.trade} · {card.evidence}"))
        else:
            if card.safety_flags and "unclear" in card.source:
                st.warning("The photo is unclear, but the sentence names a hazard, so the card goes out now. "
                           "Safety first, better photo later.", icon=":material/warning:")
            job_card(card)
            with st.container(horizontal=True, gap="small"):
                st.badge(f"Confidence: {card.confidence}",
                         color={"high": "green", "medium": "blue"}.get(card.confidence, "orange"))
                st.badge("Matches a past-job issue" if card.issue in {j.issue for j in past}
                         else "New issue name: fewer comparables", icon=":material/link:", color="gray",
                         help="Cards that reuse a past-job issue name get same-issue comparables on Find a pro and "
                              "Negotiate.")
            st.caption(f":material/visibility: **Evidence:** {safe_md(card.evidence)}")
            if st.button("Follow this job through the demo", icon=":material/arrow_forward:", type="primary",
                         on_click=_follow_new, args=(card,)):
                st.switch_page("app_pages/safety.py")
else:
    st.caption(label("Pick a recorded request. These are the synthetic sample jobs in data/sample_jobs.json.",
                     "Pick a sample request to follow."))
    cols = st.columns(3)
    for i, j in enumerate(jobs):
        with cols[i % 3].container(border=True, height="stretch"):
            p = photo_path(j.job_id)
            if p:
                st.image(str(p), width="stretch")
            st.markdown(f"**{TRADE_ICON.get(j.trade, ':material/build:')} {j.issue}**")
            st.caption(f"“{j.description}”")
            with st.container(horizontal=True, gap="small"):
                st.badge(j.severity.capitalize(), color=SEV_COLOR.get(j.severity, "blue"))
                st.badge(f"ZIP {j.zip_code}", color="gray")
                if j.job_id == st.session_state.job_id:
                    st.badge("Following", icon=":material/my_location:", color="primary")
            st.button("Follow this one", key=f"follow_{j.job_id}", icon=":material/my_location:",
                      disabled=j.job_id == st.session_state.job_id, on_click=_follow, args=(j.job_id,))

    card = current_job()
    st.subheader(label("The job card the model returns", "Your job card"), icon=":material/assignment:")
    left, right = st.columns([1, 2], gap="large")
    with left:
        p = photo_path(card.job_id)
        if p:
            st.image(str(p), caption=label("Synthetic photo (SD-Turbo, data/photos)", "Sample photo"), width="stretch")
        else:
            with st.container(border=True, height=260, horizontal_alignment="center", vertical_alignment="center"):
                st.markdown(f"# {TRADE_ICON.get(card.trade, ':material/build:')}")
                st.caption("Scoped from your own photo or sentence on this page.")
    with right:
        job_card(card)
    if annotations_on():                      # schema details are for graders only
        with st.expander("What the model is asked for (structured output)", icon=":material/data_object:"):
            st.dataframe(
                [{"Field": "trade", "Type": "one of plumbing, electrical, hvac, appliance, handyman, roofing, unknown"},
                 {"Field": "issue", "Type": "short text, a past-job issue name when one fits"},
                 {"Field": "severity", "Type": "emergency, urgent or routine (any safety flag forces emergency)"},
                 {"Field": "est_hours", "Type": "number, clamped to 0.25 to 40 in code"},
                 {"Field": "parts", "Type": "list of parts"},
                 {"Field": "safety_flags", "Type": "closed list: " + ", ".join(snap_scope.SAFETY_FLAGS)},
                 {"Field": "needs_wider_shot", "Type": "true when the photo is too unclear to judge"},
                 {"Field": "confidence, evidence", "Type": "how sure, and what in the photo and text supports it"}],
                hide_index=True, width="stretch")
            st.caption("Pydantic schema: _ModelCard in app/features/snap_scope.py. The result is a SnapCard, which "
                       "extends the shared JobCard, so every page downstream accepts it. Prompt: prompts.md.")

next_step_link(PAGE)
chapter_footer()
