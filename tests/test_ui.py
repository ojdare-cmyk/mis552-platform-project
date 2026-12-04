"""Headless UI smoke test: every page loads with no exception, for every sample job, and both gates work.

Run from the repo root:
    python -m pytest tests/test_ui.py -q
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "app.py")
PAGES = ["app_pages/home.py", "app_pages/snap_scope.py", "app_pages/safety.py", "app_pages/find_pro.py",
         "app_pages/booking.py", "app_pages/negotiate.py", "app_pages/governance.py", "app_pages/market.py", "app_pages/outside_agents.py"]
JOBS = ["J01", "J02", "J03", "J04", "J05", "J06"]


def _app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("job", JOBS)
@pytest.mark.parametrize("page", PAGES)
def test_page_loads(page, job):
    at = _app()
    at.session_state["job_id"] = job
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]


def _steps(at):
    return [s for s in at.status if s.label.startswith("Step ")]


def _click(at, label):
    btn = next(b for b in at.button if b.label == label)
    btn.click().run()
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("job", JOBS)
def test_booking_plan_gate_and_trace(job):
    at = _app()
    at.session_state["job_id"] = job
    at.switch_page("app_pages/booking.py").run()
    assert not _steps(at), "no trace before approval"
    _click(at, "Approve plan")
    assert len(_steps(at)) >= 2, "trace renders after approval"


def test_step_cap_stops_loop():
    at = _app()
    at.switch_page("app_pages/booking.py").run()
    at.slider(key="step_cap").set_value(3).run()
    _click(at, "Approve plan")
    assert any("step cap reached" in s.label for s in at.status)


def test_license_gate_blocks_then_deposit_after_switch():
    at = _app()
    at.session_state["job_id"] = "J06"           # AC replacement
    at.session_state["neg_pro_J06"] = "P07"      # the top-rated HVAC pro, who has no ROC license
    at.switch_page("app_pages/negotiate.py").run()
    switch = [b for b in at.button if b.label.startswith("Renegotiate with")]
    assert switch, "license gate offers a licensed pro"
    switch[0].click().run()
    _click(at, "Approve deposit")
    assert at.session_state["deposits"], "mock deposit recorded only after approval"


def test_new_homeowner_has_no_memory_on_any_page():
    at = _app()
    at.session_state["homeowner_id"] = "HO2"
    for page in PAGES:
        at.switch_page(page).run()
        assert not at.exception, (page, [e.value for e in at.exception])


def test_booking_hold_is_saved_to_memory():
    from app.shared import memory

    at = _app()
    at.switch_page("app_pages/booking.py").run()
    _click(at, "Approve plan")
    assert any(i.key == "booked_pro" and i.detail.get("job_id") == "J01" for i in memory.Store("HO1").active())


def test_outside_agent_request_is_approved_on_the_page():
    from app.shared import memory

    at = _app()
    at.switch_page("app_pages/outside_agents.py").run()
    _click(at, "Run the assistant")
    assert any("refused" in s.label for s in at.status), "the forbidden step shows as refused"
    _click(at, "Approve hold")
    assert any("via outside agent" in i.text for i in memory.Store("HO1").active())
