"""The recordings in cache/ still replay for the code as it is. A prompt edit, or any change to what a page sends the
model, breaks the byte-for-byte match, and the graded cached demo quietly falls back to scripted output.
If this fails after an intended change, re-record: python scripts/record_runs.py --backends tfidf (with a key).

    python -m pytest tests/test_recorded_demo.py -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import booking_agent, find_pro, safety_triage, snap_scope   # noqa: E402
from app.shared import data, llm, memory                                       # noqa: E402

pytestmark = pytest.mark.skipif(not (ROOT / "cache" / "triage_labeler.json").exists(), reason="no recordings yet")


@pytest.fixture(autouse=True)
def real_recordings(monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", ROOT / "cache")
    monkeypatch.setattr(snap_scope, "CACHE", ROOT / "cache" / "snap_scope.json")


def J(jid):
    return next(j for j in data.sample_jobs() if j.job_id == jid)


@pytest.mark.parametrize("job", ["J01", "J03", "J04", "J06"])
def test_triage_replays(job):
    assert safety_triage.triage(J(job)).source.startswith("cached")


@pytest.mark.parametrize("job", ["J01", "J02", "J03", "J04", "J05", "J06"])
def test_price_explanation_replays(job):
    c = J(job)
    pr = find_pro.price_range(c, data.past_jobs())
    if pr:
        assert find_pro.explain_range(c, pr, data.past_jobs())["source"].startswith(("cached", "template (cached"))


@pytest.mark.parametrize("job", ["J01", "J02", "J03", "J04", "J05", "J06"])
def test_booking_plan_replays(job):
    c = J(job)
    sent = []
    real = llm.call

    def spy(feature, *a, **k):
        r = real(feature, *a, **k)
        sent.append((feature, r.source))
        return r
    llm.call = spy
    try:
        booking_agent.plan(c, emergency=safety_triage.triage(c).label == "emergency")
    finally:
        llm.call = real
    assert ("booking_plan", "cached") in sent


# The booking agent's own steps are not checked here: they must be re-recorded after the Dec 4 booking fixes
# (reminder on a text reply; availability only after a passing license check). Add a check when they are.
