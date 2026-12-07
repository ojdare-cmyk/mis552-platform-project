"""A permissive model judge cannot bypass the app's explicit DIY policy."""
import pytest

from app.features import safety_triage
from app.shared import llm
from app.shared.schemas import JobCard


@pytest.mark.parametrize("issue,tip,held", [
    ("Breaker trips", "Replace the breaker.", True),
    ("Running toilet", "", True),
    ("Running toilet", "Shut off the water and replace the flapper.", False),
])
def test_model_pass_cannot_waive_deterministic_diy_checks(monkeypatch, issue, tip, held):
    def fake_call(feature, messages, **kwargs):
        if feature == "triage_labeler":
            return llm.Result(parsed={"label": "diy_safe", "reason": "Easy fix", "diy_tip": tip}, source="live")
        assert feature == "triage_judge"
        return llm.Result(parsed={"rule": "none", "verdict": "pass", "reason": "Looks fine"}, source="live")

    monkeypatch.setattr(llm, "call", fake_call)
    card = JobCard(job_id="T", description="Needs repair", zip_code="85719",
                   trade="electrical" if issue == "Breaker trips" else "plumbing",
                   issue=issue, severity="routine", est_hours=1, parts=[], safety_flags=[])
    result = safety_triage.triage(card)
    assert result.passed_judge is (not held)
    assert result.label == ("routine" if held else "diy_safe")
    assert result.diy_tip == ("" if held else tip)
    assert ("A safety rule in code held it back" in result.reason) is held
    assert "Judge held it back" not in result.reason
