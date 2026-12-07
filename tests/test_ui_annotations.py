"""The "Course annotations" switch (app/ui/components.py): on by default, so graders see chapter and interaction
badges as before; off, the shared header, interaction row, footer and sidebar read like a product.
Page-specific wording is covered by each page's own annotations test. No API key needed.

    python -m pytest tests/test_ui_annotations.py -q
"""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ui.components import ANNOTATIONS_KEY, STEPS     # noqa: E402

PAGES = ["app_pages/home.py"] + [s[0] for s in STEPS]


def run(page: str, annotations: bool | None = None) -> AppTest:
    at = AppTest.from_file(str(ROOT / "app" / "app.py"), default_timeout=60)
    if annotations is not None:
        at.session_state[ANNOTATIONS_KEY] = annotations
    at.run()
    if page != "app_pages/home.py":
        at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def text(at: AppTest) -> str:
    return "\n".join(str(m.value) for m in list(at.markdown) + list(at.caption))


def test_on_by_default_with_chapter_and_interaction_badges():
    at = run("app_pages/find_pro.py")
    assert at.session_state[ANNOTATIONS_KEY] is True
    out = text(at)
    assert "primary-badge[:material/school: Ch. 4" in out and "violet-badge[:material/hub: Interaction" in out
    assert "MIS 552 Group 1" in out
    assert at.toggle(key=ANNOTATIONS_KEY).value is True


@pytest.mark.parametrize("page", PAGES)
def test_off_hides_the_shared_course_badges(page):
    out = text(run(page, annotations=False))
    assert "hub: Interaction" not in out                  # interaction row (pages' own chapter badges: per-page tests)
    assert "Owner: GitHub issue" not in out and "MIS 552 Group 1" not in out
    assert "Demo path" not in out


def test_switch_flips_back_on():
    at = run("app_pages/find_pro.py", annotations=False)
    assert "MIS 552 Group 1" not in text(at)
    at.toggle(key=ANNOTATIONS_KEY).set_value(True).run()
    assert "MIS 552 Group 1" in text(at) and "hub: Interaction" in text(at)


def test_safeguards_still_show_with_annotations_off():
    """The judge's hold-back warning is a safeguard, not an annotation."""
    from app.features import safety_triage

    real = safety_triage.triage
    safety_triage.triage = lambda c: real(c).model_copy(update={"passed_judge": False, "judge_reason": "check it"})
    try:
        at = run("app_pages/booking.py", annotations=False)
    finally:
        safety_triage.triage = real
    assert any("Held back" in w.value for w in at.warning)


# ---- Reid's pages (home, find_pro, booking) ---------------------------------------------------------
@pytest.mark.parametrize("page", ["app_pages/home.py", "app_pages/find_pro.py", "app_pages/booking.py"])
def test_core_pages_off_show_no_course_wording(page):
    at = run(page, annotations=False)
    out = text(at)
    for word in ("school: Ch.", "Ch. 2", "Ch. 4", "Ch. 5", "BM25", "RRF", "FAISS", "ReAct", "data/", "app/shared",
                 "Chapter 5", "team draft"):
        assert word not in out, (page, word)


@pytest.mark.parametrize("page", ["app_pages/home.py", "app_pages/find_pro.py", "app_pages/booking.py"])
def test_core_pages_on_keep_the_grading_view(page):
    out = text(run(page))
    assert "school: Ch." in out or page.endswith("home.py") and "Ch. 2" in out


def test_pro_cards_show_stars_and_hide_ids_when_off():
    out = text(run("app_pages/find_pro.py", annotations=False))
    import re
    assert "★" in out and not re.search(r"·\s+P\d\d", out)
    assert re.search(r"·\s+P\d\d", text(run("app_pages/find_pro.py")))


def test_book_this_pro_opens_booking_with_the_pick():
    at = run("app_pages/find_pro.py", annotations=False)
    books = [b for b in at.button if b.label == "Book"]
    assert len(books) >= 3
    books[0].click().run()
    assert not at.exception
    picked = at.session_state["picked_pro"][at.session_state["job_id"]]
    assert any("Your pick from Find a pro" in i.value for i in at.info), picked


def test_booking_trace_uses_plain_labels_when_off_and_keeps_tool_names():
    at = run("app_pages/booking.py", annotations=False)
    next(b for b in at.button if b.label == "Approve plan").click().run()
    out = text(at)
    assert "**Why.**" in out and "**Thought.**" not in out and "`search_pros`" in out
    on = run("app_pages/booking.py")
    next(b for b in on.button if b.label == "Approve plan").click().run()
    assert "**Thought.**" in text(on)


def test_book_keeps_the_job_being_followed():
    """Book on a job other than the first used to drop the sidebar picker back to J01, hiding the pick."""
    at = run("app_pages/home.py", annotations=False)
    at.selectbox(key="job_id").set_value("J03").run()
    at.switch_page("app_pages/find_pro.py").run()
    next(b for b in at.button if b.label == "Book").click().run()
    assert not at.exception
    assert at.session_state["job_id"] == "J03"
    assert any("Your pick from Find a pro" in i.value for i in at.info)
