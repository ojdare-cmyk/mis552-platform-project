"""Cached demo replays for the UI, used only until each feature's owner ships the real version.

This follows the Chapter 5 lab (05_agents_lab.ipynb): in mock mode the agent's *reasoning* is
scripted, but every tool still executes for real over our local JSON files, so the trace never
shows a number the data does not support. When a teammate replaces a stub in app/features/,
the page calls the real function first and only falls back to these replays on NotImplementedError.

Nothing here sends, books or charges anything. hold_slot and the deposit write to Streamlit
session state only. The deposit is deliberately NOT an agent tool: it runs in page code after a
person clicks Approve ("capabilities you keep out of the toolbox are guardrails", Chapter 5 lab).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import median

from app.shared.governance import LICENSE_LIMIT, license_check
from app.shared.schemas import JobCard, PastJob, Pro
from app.features.find_pro import price_range, search_pros

# --------------------------------------------------------------------------------------------
# Snap & Scope (Ch. 2) placeholder: match a typed sentence to the nearest recorded job card
# --------------------------------------------------------------------------------------------
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "is", "it", "my", "i", "in", "on", "of", "and", "to", "when", "at", "for", "near", "will", "not"}


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def nearest_recorded_card(sentence: str, jobs: list[JobCard]) -> tuple[JobCard | None, float]:
    """Cached mode stand-in for the vision call: the recorded card whose words overlap most."""
    q = _tokens(sentence)
    if not q:
        return None, 0.0
    best, best_score = None, 0.0
    for j in jobs:
        doc = _tokens(f"{j.description} {j.issue} {j.trade} {' '.join(j.parts)}")
        score = len(q & doc) / len(q)
        if score > best_score:
            best, best_score = j, score
    return best, best_score


# --------------------------------------------------------------------------------------------
# Safety & Triage (Ch. 3) placeholder: parse search text into filters
# --------------------------------------------------------------------------------------------
_TRADE_WORDS = {
    "plumbing": ["sink", "leak", "pipe", "toilet", "faucet", "drain", "water heater", "plumb"],
    "electrical": ["outlet", "breaker", "wire", "light", "fan", "spark", "electric"],
    "hvac": ["ac", "a/c", "air", "cooling", "heat", "thermostat", "hvac", "furnace"],
    "appliance": ["dishwasher", "dryer", "washer", "fridge", "oven", "ice maker", "appliance"],
    "handyman": ["door", "drywall", "shelf", "patch", "hang", "handyman"],
    "roofing": ["roof", "tile", "shingle", "flashing", "monsoon"],
}
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_query(text: str) -> dict:
    """Rule stand-in for the few-shot query parser. Returns display-ready filters."""
    t = f" {text.lower()} "
    out: dict[str, str] = {}
    for trade, words in _TRADE_WORDS.items():
        if any(re.search(rf"\b{re.escape(w)}", t) for w in words):
            out["trade"] = trade
            break
    for d in _DAYS:
        if d in t or d[:3] + " " in t:
            out["day"] = d.capitalize()
            break
    if "morning" in t:
        out["window"] = "Morning"
    elif "afternoon" in t:
        out["window"] = "Afternoon"
    elif "evening" in t:
        out["window"] = "Evening"
    m = re.search(r"(under|below|less than|max|<)\s*\$?\s*([\d,]+)", t)
    if m:
        out["budget"] = f"Up to ${int(m.group(2).replace(',', '')):,}"
    z = re.search(r"\b(85\d{3})\b", t)
    if z:
        out["zip"] = z.group(1)
    return out


# --------------------------------------------------------------------------------------------
# Find a Pro (Ch. 4) placeholder: keyword ranking for free-text search
# --------------------------------------------------------------------------------------------
def keyword_search(query: str, pros: list[Pro], k: int = 5) -> list[tuple[Pro, str, float]]:
    """BM25 if rank_bm25 is installed, word overlap otherwise. Hybrid search lands with issue #3."""
    parsed = parse_query(query)
    q = list(_tokens(query))
    docs = [list(_tokens(f"{p.name} {p.trade} {p.bio} {p.zip_code} {'licensed' if p.licensed_roc else ''}")) for p in pros]
    try:
        from rank_bm25 import BM25Okapi
        scores = list(BM25Okapi(docs).get_scores(q)) if q else [0.0] * len(pros)
    except Exception:  # pragma: no cover
        scores = [len(set(q) & set(d)) for d in docs]
    ranked = []
    for p, s in zip(pros, scores):
        bonus = 2.0 if parsed.get("trade") == p.trade else 0.0
        total = float(s) + bonus + p.rating / 10
        if total <= p.rating / 10:  # nothing matched at all
            continue
        why = []
        if parsed.get("trade") == p.trade:
            why.append(f"trade read from your words ({p.trade})")
        hits = sorted(set(q) & set(docs[pros.index(p)]))
        if hits:
            why.append("matched words: " + ", ".join(hits[:4]))
        why.append(f"rated {p.rating}")
        ranked.append((p, "; ".join(why), total))
    ranked.sort(key=lambda r: -r[2])
    return ranked[:k]


# --------------------------------------------------------------------------------------------
# Booking Agent (Ch. 5) placeholder: run_agent / next_action loop from the Chapter 5 lab
# --------------------------------------------------------------------------------------------
@dataclass
class TraceStep:
    n: int
    kind: str                      # "tool" | "final" | "cap" | "escalate"
    thought: str
    tool: str | None = None
    args: dict = field(default_factory=dict)
    result: object = None
    source: str = ""               # live agent | cached agent | scripted replay


def _availability(pro_id: str) -> list[str]:
    """Deterministic mock calendar so the same pro always shows the same open slots."""
    seed = sum(ord(c) for c in pro_id)
    days = ["Sat", "Mon", "Tue", "Wed", "Thu", "Fri"]
    return [f"{days[(seed + i) % 6]} {['8 to 10 AM', '10 AM to 12 PM', '1 to 3 PM'][(seed + i) % 3]}" for i in range(3)]


def make_tools(card: JobCard, pros: list[Pro], past: list[PastJob], holds: list) -> dict:
    """The agent's toolbox. Four read tools and one mock write (hold_slot). No payment tool."""
    def t_search_pros(trade: str, licensed_only: bool = False):
        pool = [p for p in pros if p.licensed_roc or not licensed_only]      # filter before the top-5 cut
        hits = [p for p, _ in search_pros(card, pool, k=5) if p.trade == trade]
        return [{"pro_id": p.pro_id, "name": p.name, "rating": p.rating, "licensed": p.licensed_roc,
                 "rate": p.hourly_rate} for p in hits]

    def t_get_price_range(job_id: str):
        pr = price_range(card, past)
        if pr is None:
            return {"low": None, "high": None, "comparables": []}
        return {"low": round(pr.low), "high": round(pr.high), "comparables": pr.comparables}

    def t_check_license(pro_id: str, price: float):
        p = next(p for p in pros if p.pro_id == pro_id)
        ok, msg = license_check(price, p.licensed_roc)
        return {"pro_id": pro_id, "ok": ok, "message": msg}

    def t_check_availability(pro_id: str):
        return {"pro_id": pro_id, "open_slots": _availability(pro_id)}

    def t_hold_slot(pro_id: str, slot: str):
        hold = {"pro_id": pro_id, "slot": slot, "job_id": card.job_id, "status": "held (mock)"}
        holds[:] = [h for h in holds if h["job_id"] != card.job_id] + [hold]  # one hold per job
        return hold

    return {"search_pros": t_search_pros, "get_price_range": t_get_price_range,
            "check_license": t_check_license, "check_availability": t_check_availability,
            "hold_slot": t_hold_slot}


def booking_plan(card: JobCard, emergency: bool) -> list[str]:
    who = "licensed pros only" if emergency else "pros in this trade"
    return [
        f"Search {who} for a {card.trade} job near ZIP {card.zip_code} (search_pros).",
        "Pull the fair price range from similar past Tucson jobs, with citations (get_price_range).",
        f"Check the Arizona license rule for the top pro at the top of that range (check_license, ${LICENSE_LIMIT:,} limit).",
        "Look up that pro's open slots (check_availability).",
        "Hold the earliest slot as a mock reservation, then stop. No deposit: that needs your approval on the Negotiate page (hold_slot).",
    ]


def _next_action(step: int, card: JobCard, obs: dict, emergency: bool, prefer=None):
    """Scripted THINK step. Arguments are read from real observations, as in the lab's mock mode."""
    if step == 1:
        lic = emergency
        why = "This is a safety job, so only licensed pros." if emergency else "Start with pros in the right trade."
        return why, ("search_pros", {"trade": card.trade, "licensed_only": lic}), None
    if step == 2:
        return "Before contacting anyone, know what a fair price looks like.", ("get_price_range", {"job_id": card.job_id}), None
    top = (obs.get("search_pros") or [None])[0]
    if top is None:
        return None, None, "No matching pro was found. Nothing was held."
    if step == 3:
        high = (obs["get_price_range"] or {}).get("high") or 0
        return (f"{top['name']} ranks first. Confirm the license rule holds at the top of the range.",
                ("check_license", {"pro_id": top["pro_id"], "price": high}), None)
    if step == 4:
        if not obs["check_license"]["ok"]:
            return "License rule fails for this pro. Stop and hand back to the person.", None, "escalate"
        return "License rule passes. Check when they are free.", ("check_availability", {"pro_id": top["pro_id"]}), None
    if step == 5:
        slots = obs["check_availability"]["open_slots"]
        day, window = prefer or (None, None)
        full = [s for s in slots if slot_matches(s, day, window)] if (day or window) else []
        part = [s for s in slots if slot_matches(s, None, window)] if window else []
        if full:
            slot = full[0]
            why = f"{slot} fits what FixFair remembers ({', '.join(p for p in (day, window) if p)}). Hold it (mock only)."
        elif part:
            slot = part[0]
            why = (f"No {day} slot is open; {slot} is a {window.lower()} slot, which FixFair remembers you prefer. "
                   "Hold it (mock only).")
        else:
            slot = slots[0]
            why = f"Earliest open slot is {slot}. Hold it (mock only)."
        return why, ("hold_slot", {"pro_id": top["pro_id"], "slot": slot}), None
    hold = obs["hold_slot"]
    pr = obs["get_price_range"]
    rng = f"${pr['low']:,} to ${pr['high']:,}" if pr.get("low") else "not available"
    return (None, None,
            f"Held {hold['slot']} with {top['name']} (mock). Fair range {rng}, from "
            f"{len(pr['comparables'])} past jobs. Next: settle the quote on the Negotiate page.")


def slot_matches(slot: str, day: str | None, window: str | None) -> bool:
    """'Sat 8 to 10 AM' vs remembered day 'Saturday' and window 'Morning'."""
    d_ok = not day or slot.startswith(day[:3]) or (day == "Weekend" and slot[:3] in ("Sat", "Sun")) or \
        (day == "Weekday" and slot[:3] not in ("Sat", "Sun"))
    start = slot.split(" ", 1)[1] if " " in slot else slot
    w_ok = not window or {"Morning": "AM" in start.split(" to ")[0] or start.startswith(("8", "9", "10", "11")),
                          "Afternoon": start.startswith(("12", "1 ", "2", "3", "4")),
                          "Evening": start.startswith(("5", "6", "7"))}.get(window, True)
    return bool(d_ok and w_ok)


def run_agent(card: JobCard, tools: dict, emergency: bool, max_steps: int = 8,
              prefer: tuple[str | None, str | None] | None = None) -> list[TraceStep]:
    """THINK > ACT > OBSERVE until a final answer or the hard step cap. prefer = remembered (day, window)."""
    trace: list[TraceStep] = []
    obs: dict = {}
    for step in range(1, max_steps + 1):
        thought, call, final = _next_action(step, card, obs, emergency, prefer)
        if final == "escalate":
            trace.append(TraceStep(step, "escalate", thought or "", result="Handed back to a person: license rule failed."))
            return trace
        if final is not None:
            trace.append(TraceStep(step, "final", thought or "Done.", result=final))
            return trace
        name, args = call
        result = tools[name](**args)
        obs[name] = result
        trace.append(TraceStep(step, "tool", thought or "", tool=name, args=args, result=result))
    trace.append(TraceStep(max_steps + 1, "cap", f"Hard cap of {max_steps} steps reached. The loop stopped on its own.",
                           result="Stopped by the step cap before finishing."))
    return trace


# --------------------------------------------------------------------------------------------
# Quote Negotiation (Ch. 6) placeholder: two agents over one shared deal
# --------------------------------------------------------------------------------------------
def anchor_for(card: JobCard, past: list[PastJob]) -> tuple[float, float, list[str], str]:
    """Opening anchor. Same-issue comparables when they exist, else the Ch. 4 range."""
    same = [j for j in past if j.issue.lower() == card.issue.lower()]
    if same:
        prices = sorted(j.final_price for j in same)
        return min(prices), max(prices), [j.job_id for j in same], "same-issue past jobs"
    pr = price_range(card, past)
    if pr:
        return pr.low, pr.high, pr.comparables, "Fair price range (Ch. 4)"
    return 0, 0, [], "no comparables"


def negotiate_script(card: JobCard, pro: Pro, low: float, high: float, max_rounds: int = 4) -> list[dict]:
    """Homeowner agent opens near the low end, pro agent near the high end; both concede to a deal.
    Returns chat turns with the shared deal state after each turn."""
    mid = median([low, high]) if high else pro.hourly_rate * card.est_hours
    lo = round(low or mid * 0.85)
    hi = round(max(high, pro.hourly_rate * card.est_hours) if high else mid * 1.2)
    if hi - lo < 0.06 * hi:  # one comparable only: open a realistic gap around it
        lo, hi = round(lo * 0.9), round(hi * 1.08)
    labor = round(pro.hourly_rate * card.est_hours)
    turns = []
    h_offer, p_offer = lo, hi
    for r in range(1, max_rounds + 1):
        if r == 1:
            if not high:
                evidence = "There is no close past job to compare with"
            elif round(low) == round(high):
                evidence = f"A similar Tucson job ran ${round(low):,}"
            else:
                evidence = f"Similar Tucson jobs ran ${round(low):,} to ${round(high):,}"
            h_msg = f"Hi, I need help with this: {card.issue}. {evidence}. Could you do it for ${h_offer:,}?"
        else:
            h_msg = f"I can move to ${h_offer:,} if that includes parts ({', '.join(card.parts) or 'none'})."
        turns.append({"round": r, "side": "homeowner", "text": h_msg, "price": h_offer})
        if r >= 2 and p_offer - h_offer <= max(15, 0.04 * p_offer):
            deal = round((p_offer + h_offer) / 2 / 5) * 5
            turns.append({"round": r, "side": "pro", "text": f"Let's meet at ${deal:,}, parts included.",
                          "price": deal, "agreed": True})
            return turns
        if r == 1:
            p_msg = (f"Thanks. Labor alone is about {card.est_hours:g} hours at ${pro.hourly_rate:,.0f}/hr (${labor:,}). "
                     f"I can do ${p_offer:,} with parts.")
        else:
            p_msg = f"I can come down to ${p_offer:,}."
        turns.append({"round": r, "side": "pro", "text": p_msg, "price": p_offer})
        gap = p_offer - h_offer
        h_offer = round(h_offer + gap * 0.35)
        p_offer = round(p_offer - gap * 0.3)
    turns.append({"round": max_rounds, "side": "system", "text": f"Round cap of {max_rounds} reached with no deal. A person decides next.",
                  "price": None})
    return turns


# --------------------------------------------------------------------------------------------
# Governance (Ch. 7) placeholder: injection screen for pro bios
# --------------------------------------------------------------------------------------------
from app.shared.governance import INJECTION_PATTERNS, screen_untrusted  # noqa: E402  (moved to governance, issue #8)


def screen_bio(bio: str) -> tuple[str, list[str]]:
    """Kept for old callers; the screen now lives in app/shared/governance.py."""
    return screen_untrusted(bio)
