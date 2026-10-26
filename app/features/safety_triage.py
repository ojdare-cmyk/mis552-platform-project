"""Safety & Triage: few-shot labels, JSON output, LLM judge before a card goes live.
Owner: open, claim it on GitHub  |  Chapter 3
Status: stub. Replace the cached logic with the real model call; keep the signature."""
from app.shared.schemas import JobCard, TriageResult

DANGER = ("gas", "sparking", "exposed wire", "smoke", "structural", "panel")

def triage(card: JobCard) -> TriageResult:
    """Cached rule version for the demo. Live version: few-shot prompt + judge."""
    text = (card.issue + " " + card.description).lower()
    if any(d in text for d in DANGER) or card.safety_flags:
        return TriageResult(label="emergency", passed_judge=True,
                            reason="Safety flag found: licensed pro only, no DIY advice.")
    label = "urgent" if card.severity == "urgent" else "routine"
    return TriageResult(label=label, passed_judge=True, reason="No safety flags.")
