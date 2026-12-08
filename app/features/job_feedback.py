"""Customer feedback on completed jobs (professor's suggestion at the Dec 7 presentation).

Without feedback FixFair stops at the booking and never learns whether it was right. Four short answers close the
loop: did the pro fix it, what you paid, a star rating, and how urgent the job really was, plus an optional comment.

Built from three plans (docs/job_feedback_design.md):
- a plain review form (plan A),
- feedback that feeds the platform (plan B), kept as previews so the live price range and ranking never move,
- feedback treated as untrusted input (plan C): verified bookings only, checked in code, flagged rows wait for a person.

Who may leave feedback: only the homeowner who approved the deposit for that job, once per job. Nobody can review a
pro they never hired, and switching the sidebar to another homeowner doesn't borrow someone else's deposit.

What code checks before a row counts (no model call, so it works in cached mode):
    price outside expected band     final price below 0.75 x the range's low or above 1.33 x its high
    thin data                       the range comes from fewer than THIN_DATA past jobs and the price is outside it
    paid more than agreed           final price more than 25% over the approved deal
    triage miss                     homeowner says it was more urgent than FixFair said (safety direction)
    hazard in the comment           gas, sparks, smoke, fire, flooding, shock, burns
    not fixed                       the pro did not fix it
    injection removed               instruction-like sentences were dropped from the comment
    review burst                    the pro already has BURST_LIMIT reviews today (a ring of fake 5-star reviews)
A row with any flag waits in the review queue; a row with none counts right away. Comments are redacted for PII and
screened for injection before they are stored, and sanitized again when shown.

What feedback changes, and what it never changes:
    fair price      counted prices are shown as a preview of the next range ("with feedback"); the live range on Find a
                    pro still uses data/past_jobs.json only, until a person adds them to the data. The preview takes at
                    most half as many customer prices as there are real comparables (the newest, at least one), so
                    fakes that pass the checks stay a minority of the preview
    pro rating      a smoothed score (the listed rating counts as PRIOR_WEIGHT reviews), so two reviews can't make or
                    break a pro. Shown next to the listed rating. Find a pro still ranks by fit, not by stars
    triage audit    counts of "as urgent as we said / less / more" for the trust team
    new pros        share of feedback (booked jobs) that went to new pros, against their share of the directory, to catch
                    the rich-get-richer loop ratings can start
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date

from pydantic import BaseModel, Field

from app.features import find_pro as fp
from app.shared.governance import redact, screen_untrusted
from app.shared.memory import locked, state_dir, write_json_atomic
from app.shared.schemas import JobCard, PastJob, PriceRange, Pro

FIXED = {"yes": "Yes, it's fixed", "partly": "Partly", "no": "No"}
URGENCY = {"as_said": "As urgent as FixFair said", "less": "Less urgent", "more": "More urgent"}
PRIOR_WEIGHT = 10            # the listed rating counts as 10 reviews in the smoothed score (5 let 3 fake 1-star
                             # reviews drop a 4.9 pro to 3.44 in tests/test_fake_reviews.py)
NEW_PRO_YEARS = 5            # a pro with this many years in business or fewer counts as new (7 of 40 pros)
PRICE_LOW, PRICE_HIGH = 0.75, 1.33   # a final price outside [0.75 x low, 1.33 x high] of the fair range is flagged
OVER_AGREED = 0.25           # paying more than 25% over the approved deal is flagged
MAX_PRICE = 50_000
MAX_COMMENT = 500
BURST_LIMIT = 2              # a pro's 3rd review on the same day waits for a person
THIN_DATA = 4                # under 4 real comparables the range is min to max, so one fake price stretches it
HAZARD = re.compile(r"\b(gas|spark\w*|smok\w*|fire|flood\w*|shock\w*|burn\w*|scorch\w*|carbon monoxide)\b", re.I)


class Feedback(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    homeowner_id: str
    job_id: str
    pro_id: str
    trade: str
    issue: str
    zip_code: str
    severity: str                  # what FixFair said
    agreed_price: float            # the approved deal
    fixed: str                     # yes | partly | no
    final_price: float
    rating: int                    # 1-5
    urgency: str                   # as_said | less | more
    comment: str = ""              # redacted and screened
    removed: list[str] = []        # sentences the injection screen dropped
    flags: list[str] = []
    status: str = "counted"        # counted | needs_review
    created: str = Field(default_factory=lambda: date.today().isoformat())


# ---- storage (state/feedback.json, one shared file, locked for read-modify-write) ---------------------------------
def _path():
    return state_dir() / "feedback.json"


def load() -> list[Feedback]:
    p = _path()
    return [Feedback(**r) for r in json.loads(p.read_text())] if p.exists() else []


def _save(rows: list[Feedback]) -> None:
    write_json_atomic(_path(), [r.model_dump() for r in rows])


# ---- who may leave feedback --------------------------------------------------------------------------------------
def verified_booking(deposits: list[dict], job_id: str, homeowner_id: str) -> dict | None:
    """The deposit this homeowner approved for this job (the latest one), or None. Feedback needs one."""
    return next((d for d in reversed(deposits) if d["job_id"] == job_id and d.get("homeowner_id") == homeowner_id),
                None)


def mine(homeowner_id: str, job_id: str) -> Feedback | None:
    return next((r for r in load() if r.homeowner_id == homeowner_id and r.job_id == job_id), None)


# ---- checks ------------------------------------------------------------------------------------------------------
def clean_comment(text: str) -> tuple[str, list[str]]:
    kept, removed = screen_untrusted(redact((text or "").strip()))
    return kept[:MAX_COMMENT], removed


def check(card: JobCard, agreed_price: float, fixed: str, final_price: float, urgency: str, comment: str,
          removed: list[str], past: list[PastJob]) -> list[str]:
    flags = []
    pr = fp.price_range(card, past)
    if pr and not (pr.low * PRICE_LOW <= final_price <= pr.high * PRICE_HIGH):
        flags.append(f"Price outside the expected band (${pr.low * PRICE_LOW:,.0f} to ${pr.high * PRICE_HIGH:,.0f})")
    elif pr and len(pr.comparables) < THIN_DATA and not pr.low <= final_price <= pr.high:
        flags.append(f"Few past jobs for this issue: a person checks prices outside ${pr.low:,.0f} to ${pr.high:,.0f}")
    if agreed_price and final_price > agreed_price * (1 + OVER_AGREED):
        flags.append(f"Paid {final_price / agreed_price - 1:.0%} more than the agreed ${agreed_price:,.0f}")
    if urgency == "more" and card.severity != "emergency":
        flags.append(f"Possible triage miss: more urgent than '{card.severity}'")
    hazard = HAZARD.search(comment)
    if hazard:
        flags.append(f"Comment mentions a hazard ({hazard.group(0).lower()})")
    if fixed == "no":
        flags.append("Not fixed")
    if removed:
        flags.append("Instruction-like text removed from the comment")
    return flags


def submit(homeowner_id: str, card: JobCard, deposit: dict | None, fixed: str, final_price: float, rating: int,
           urgency: str, comment: str, past: list[PastJob]) -> Feedback:
    """Validate, check and store one feedback row. Raises ValueError when it can't be accepted."""
    if not deposit or deposit["job_id"] != card.job_id:
        raise ValueError("Only a booked job with an approved deposit can get feedback.")
    if deposit.get("homeowner_id") != homeowner_id:
        raise ValueError("Only the homeowner who approved the deposit can leave feedback for this job.")
    if fixed not in FIXED or urgency not in URGENCY:
        raise ValueError("Pick one answer for each question.")
    if not 1 <= int(rating) <= 5:
        raise ValueError("Rating must be 1 to 5 stars.")
    if not 0 < float(final_price) <= MAX_PRICE:
        raise ValueError(f"Final price must be between $1 and ${MAX_PRICE:,}.")
    text, removed = clean_comment(comment)
    flags = check(card, float(deposit["price"]), fixed, float(final_price), urgency, text, removed, past)
    row = Feedback(homeowner_id=homeowner_id, job_id=card.job_id, pro_id=deposit["pro_id"], trade=card.trade,
                   issue=card.issue, zip_code=card.zip_code, severity=card.severity,
                   agreed_price=float(deposit["price"]), fixed=fixed, final_price=round(float(final_price), 2),
                   rating=int(rating), urgency=urgency, comment=text, removed=removed, flags=flags,
                   status="needs_review" if flags else "counted")
    with locked("feedback"):
        rows = load()
        if any(r.homeowner_id == homeowner_id and r.job_id == card.job_id for r in rows):
            raise ValueError("You already left feedback for this job. Withdraw it first to change it.")
        today = sum(r.pro_id == row.pro_id and r.created == row.created for r in rows)
        if today >= BURST_LIMIT:
            row.flags.append(f"Review burst: {today + 1} reviews for this pro today")
            row.status = "needs_review"
        _save(rows + [row])
    return row


def withdraw(homeowner_id: str, feedback_id: str) -> None:
    """A homeowner can take back their own feedback, never someone else's."""
    with locked("feedback"):
        _save([r for r in load() if not (r.id == feedback_id and r.homeowner_id == homeowner_id)])


def approve(feedback_id: str) -> None:
    """Trust team: a person reviewed a flagged row and lets it count."""
    with locked("feedback"):
        rows = load()
        for r in rows:
            if r.id == feedback_id:
                r.status = "counted"
        _save(rows)


# ---- what feedback changes (previews and monitors) ---------------------------------------------------------------
def as_past_job(row: Feedback) -> PastJob:
    return PastJob(job_id=f"F-{row.id[:4].upper()}", trade=row.trade, issue=row.issue, zip_code=row.zip_code,
                   final_price=row.final_price)


def range_preview(card: JobCard, past: list[PastJob], rows: list[Feedback]) -> tuple[PriceRange | None,
                                                                                    PriceRange | None, list[str]]:
    """(live range, range with counted feedback prices added, the feedback ids that joined). Never saved.
    Customer prices are capped at half the real comparables (the newest first, at least one), so they stay a minority."""
    before = fp.price_range(card, past)
    cap = max(1, len(before.comparables) // 2) if before else 0
    counted = sorted((r for r in rows if r.status == "counted" and r.trade == card.trade
                      and r.issue.lower() == card.issue.lower()), key=lambda r: r.created, reverse=True)
    extra = [as_past_job(r) for r in counted[:cap]]
    after = fp.price_range(card, past + extra)
    joined = [c for c in (after.comparables if after else []) if c.startswith("F-")]
    return before, after, joined


def smoothed_rating(pro: Pro, rows: list[Feedback]) -> tuple[float, int]:
    """(score, number of counted reviews). The listed rating counts as PRIOR_WEIGHT reviews."""
    stars = [r.rating for r in rows if r.pro_id == pro.pro_id and r.status == "counted"]
    return round((PRIOR_WEIGHT * pro.rating + sum(stars)) / (PRIOR_WEIGHT + len(stars)), 2), len(stars)


def is_new(pro_raw: dict) -> bool:
    return int(pro_raw.get("years_in_business", 99)) <= NEW_PRO_YEARS


def new_pro_share(rows: list[Feedback], pros_raw: list[dict]) -> tuple[float | None, float]:
    """(share of feedback rows for new pros, share of the directory that is new). None when there is no feedback."""
    new = {p["pro_id"] for p in pros_raw if is_new(p)}
    base = len(new) / len(pros_raw) if pros_raw else 0.0
    if not rows:
        return None, base
    return sum(r.pro_id in new for r in rows) / len(rows), base


def triage_audit(rows: list[Feedback]) -> dict[str, int]:
    return {k: sum(r.urgency == k for r in rows) for k in URGENCY}
