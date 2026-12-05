"""Page-specific wording under the "Course annotations" switch: with it off, Snap & scope, Safety check, Negotiate,
Trust & governance, Market integrity and Outside agents show no chapter or interaction labels, and their
safeguards still show. No API key needed.

    python -m pytest tests/test_ui_annotations_pages.py -q
"""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ui.components import ANNOTATIONS_KEY     # noqa: E402

PAGES = ["app_pages/snap_scope.py", "app_pages/safety.py", "app_pages/negotiate.py", "app_pages/governance.py",
         "app_pages/market.py", "app_pages/outside_agents.py"]


def run(page: str, annotations: bool) -> AppTest:
    at = AppTest.from_file(str(ROOT / "app" / "app.py"), default_timeout=60)
    at.session_state[ANNOTATIONS_KEY] = annotations
    at.run()
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def text(at: AppTest) -> str:
    """Every visible string the tests can reach: text elements plus expander and tab labels."""
    parts = [str(e.value) for kind in ("title", "subheader", "markdown", "caption", "info", "success", "warning", "error")
             for e in getattr(at, kind)]
    parts += [str(e.label) for e in list(at.expander) + list(at.tabs)]
    return "\n".join(parts)


@pytest.mark.parametrize("page", PAGES)
def test_off_hides_chapter_and_interaction_labels(page):
    out = text(run(page, annotations=False))
    assert "Ch. " not in out and "Interaction " not in out


def test_safeguards_stay_visible_with_annotations_off():
    gov = text(run("app_pages/governance.py", annotations=False))
    assert "redacted" in gov and "Layer 1" in gov and "Refusal policy" in gov   # redaction, injection demo, refusal
    neg = text(run("app_pages/negotiate.py", annotations=False))
    assert "Gate 1: Arizona license rule" in neg and "Gate 2: your approval" in neg
    safety = text(run("app_pages/safety.py", annotations=False))
    assert "Judge: pass" in safety or "Judge: fail" in safety


@pytest.mark.parametrize("page", ["app_pages/negotiate.py", "app_pages/market.py"])
def test_pro_pickers_hide_ids_only_when_off(page):
    def options(on: bool) -> list[str]:
        return next(s for s in run(page, annotations=on).selectbox if s.label == "Pro").options

    assert any("P0" in o or "P1" in o for o in options(True))
    assert not any("P0" in o or "P1" in o for o in options(False))
