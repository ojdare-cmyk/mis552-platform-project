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
