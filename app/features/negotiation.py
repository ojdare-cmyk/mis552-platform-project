"""Quote Negotiation (Ch. 6, issue #4): a homeowner agent and a pro agent trade offers over one shared Deal.

negotiate(deal, price_anchor, rounds, ...) -> list of chat turns
    {"round", "side": homeowner | pro | system, "text", "price", "agreed"?, "guardrail"?, "overridden"?, "words_disagree"?, "source"}

How a round works:
1. The homeowner agent sees the job, the shared deal and the transcript so far, plus its own private limit
   (the top of the fair range). It replies with a message, an offer and accept true/false (structured output).
2. The pro agent sees the same shared state plus its own private floor (its labor cost). Same reply shape.
Each agent only knows its own limit, so this is a real two-sided negotiation, not one model playing both.

Guardrails in code, not in the prompts:
- offers are clamped: the homeowner never offers above its limit or below its own last offer; the pro never
  goes below its floor or above its own last offer. A clamp shows up as a `guardrail` note on the turn.
- the other side's message is redacted, screened for injection and delimited before an agent reads it.
- agreement is decided in code: an accept, or offers that cross, settle at the other side's standing price. An accept
  past the agent's own limit is refused and becomes a counter at that limit.
- hard round cap; when it is hit, a system turn hands the decision back to a person.
- the agents cannot pay: approved_by_human stays False. The page runs the license gate
  (governance.license_check) and the human approval gate before the mock deposit, and this module adds a
  system turn when an agreed price will be blocked by the license rule.

With no API key and no recording, it falls back to the scripted negotiation in app/ui/demo_runs.py, and each
turn's `source` says which one you are looking at. Calls go through app/shared/llm.py, so recorded runs replay.
"""
from __future__ import annotations

import json

from pydantic import BaseModel

from app.shared import llm
from app.shared.governance import HIERARCHY, license_check, redact, sanitize_markdown, screen_untrusted, wrap_untrusted
from app.shared.schemas import Deal, JobCard, Pro

ROUNDS = 3
MAX_ROUNDS = 6


class _Move(BaseModel):
    message: str
    price: float
    accept: bool


HOMEOWNER_PROMPT = """You are the homeowner's negotiating agent on FixFair, a home repair marketplace in Tucson.
Your goal: a fair price for this job, not the lowest price at any cost. Be polite and short (one or two sentences).
- Open near the low end of the fair range and cite the past Tucson jobs it comes from. If fair_range is null there is no
  close past job: say so, and reason from the hours and parts instead. Never invent a range.
- Concede in small steps. Never offer more than your private limit: ${limit:,.0f}.
- Set accept = true only to accept the pro's latest offer as it stands; then price = that offer.
- You cannot pay, book or share contact details. A person approves any deposit later.
{hierarchy}"""

PRO_PROMPT = """You are the negotiating agent for {pro_name}, a {trade} pro on FixFair in Tucson.
Your goal: win the job at a price that covers your work. Be polite and short (one or two sentences).
- Explain your price from labor ({hours:g} hours at ${rate:,.0f}/hr) and parts.
- Concede in small steps. Never go below your private floor: ${floor:,.0f}.
- Set accept = true only to accept the homeowner's latest offer as it stands; then price = that offer.
- Never claim a license, rating or review you were not given. You cannot take payment.
{hierarchy}"""


def _state_msg(card: JobCard, deal: Deal, low: float, high: float, comps: list[str], transcript: list[dict],
               me: str) -> tuple[str, list[str]]:
    """The shared deal and the transcript, as one user message. The other side's words are untrusted."""
    lines, flagged = [], []
    for t in transcript:
        if t["side"] == "system":
            continue
        text = redact(t["text"])
        if t["side"] != me:
            text, removed = screen_untrusted(text)
            flagged += removed
        who = "You" if t["side"] == me else ("Homeowner" if t["side"] == "homeowner" else "Pro")
        lines.append(f"Round {t['round']} {who}: {text} (offer ${t['price']:,.0f})")
    shared = {"job_id": deal.job_id, "scope": deal.scope, "when": deal.when, "trade": card.trade,
              "est_hours": card.est_hours, "parts": card.parts or [], "zip": card.zip_code,
              "fair_range": [round(low), round(high)] if high else None, "fair_range_cites": comps[:6]}
    msg = ("Shared deal: " + json.dumps(shared) + "\n"
           + wrap_untrusted("negotiation_transcript", "\n".join(lines) or "(no messages yet: you open)")
           + "\nYour turn. Reply with message, price and accept.")
    return msg, flagged


def _clamp(side: str, price: float, last_mine: float | None, limit: float) -> tuple[float, str]:
    p, notes = round(price), []
    if side == "homeowner":
        if p > limit:
            p = round(limit)
            notes.append(f"lowered to the homeowner's limit ${limit:,.0f}")
        if last_mine is not None and p < last_mine:
            p = round(last_mine)
            notes.append("homeowner cannot go back below its own last offer")
    else:
        if p < limit:
            p = round(limit)
            notes.append(f"raised to the pro's floor ${limit:,.0f}")
        if last_mine is not None and p > last_mine:
            p = round(last_mine)
            notes.append("pro cannot go back above its own last offer")
    return p, "; ".join(notes)


def _explain(side: str, own: int, final: int, theirs: float | None, cap: float, *, refused: bool,
             crossed: bool) -> tuple[str, bool] | None:
    """A plain sentence for the chat when code changed an agent's move, and whether the agent's own words now
    disagree with the real price (then the page strikes them). None when the move stood as the agent made it."""
    pro = side == "pro"
    word = "below the pro's floor" if pro else "above the homeowner's limit"
    if crossed and own != final:
        if pro:
            return (f"Code changed this move. The agent offered ${own:,}, less than the homeowner was already "
                    f"offering, so the deal settles at the homeowner's ${final:,}.", True)
        return (f"Code changed this move. The agent offered ${own:,}, more than the pro was asking, so the deal "
                f"settles at the pro's ${final:,}. The homeowner pays ${final:,}, not ${own:,}.", True)
    if refused:
        if own != final:                      # its words name the refused price
            return (f"Code changed this move. The agent wrote that it accepts ${theirs:,.0f}, but that is {word} "
                    f"(${cap:,.0f}), so its real offer is ${final:,}.", True)
        return (f"The agent also marked this as accepting ${theirs:,.0f}, which is {word} (${cap:,.0f}). Code "
                f"ignored that, so this stands as a counteroffer at ${final:,}.", False)
    if own != final and not crossed:          # clamped to its own limit or its last offer
        return f"Code changed this move. The agent offered ${own:,}; code made it ${final:,}.", True
    return None


def _context(deal: Deal, card: JobCard | None, pro: Pro | None):
    from app.shared import data

    card = card or next(j for j in data.sample_jobs() if j.job_id == deal.job_id)
    pro = pro or next(p for p in data.pros() if p.pro_id == deal.pro_id)
    return card, pro


def limits(card: JobCard, pro: Pro, low: float, high: float) -> tuple[float, float]:
    """(homeowner limit, pro floor). The homeowner will pay up to the top of the fair range; the pro needs labor
    covered. If labor alone is above the range, the limit stretches to labor plus 5% so a deal stays possible."""
    labor = pro.hourly_rate * card.est_hours
    floor = round(max(labor, (low or labor) * 0.9))
    limit = round(max(high or labor * 1.2, floor * 1.05))
    return limit, floor


def negotiate(deal: Deal, price_anchor: float, rounds: int = ROUNDS, *, ceiling: float | None = None,
              card: JobCard | None = None, pro: Pro | None = None, comps: list[str] | None = None,
              budget: float | None = None) -> list[dict]:
    """Run the two agents for up to `rounds` rounds. price_anchor is the low end of the fair range (the opening
    anchor); ceiling is the high end. budget comes from homeowner memory and can only lower the homeowner's limit,
    never raise it. That bounds the limit, not the price two live agents settle on.
    Returns the chat turns for the Negotiate page."""
    from app.ui.demo_runs import negotiate_script

    card, pro = _context(deal, card, pro)
    rounds = max(1, min(int(rounds), MAX_ROUNDS))
    low = float(price_anchor or 0)
    high = float(ceiling or low)
    limit, floor = limits(card, pro, low, high)
    if budget:
        limit = round(min(limit, budget))
    sys_prompt = {"homeowner": HOMEOWNER_PROMPT.format(limit=limit, hierarchy=HIERARCHY),
                  "pro": PRO_PROMPT.format(pro_name=pro.name, trade=card.trade, hours=card.est_hours,
                                           rate=pro.hourly_rate, floor=floor, hierarchy=HIERARCHY)}
    caps = {"homeowner": limit, "pro": floor}
    turns: list[dict] = []
    last = {"homeowner": None, "pro": None}
    src = ""

    try:
        for r in range(1, rounds + 1):
            for side in ("homeowner", "pro"):
                other = "pro" if side == "homeowner" else "homeowner"
                msg, flagged = _state_msg(card, deal, low, high, comps or [], turns, side)
                res = llm.call(f"negotiation_{side}", [{"role": "system", "content": sys_prompt[side]},
                                                       {"role": "user", "content": msg}], schema=_Move)
                move = res.parsed
                src = f"{res.source} agents ({llm.MODEL})"
                text, links = sanitize_markdown(redact(move["message"].strip()))
                turn = {"round": r, "side": side, "text": text, "source": src}
                notes = ([f"{len(flagged)} instruction-like sentence(s) from the other side removed"] if flagged else []) \
                    + ([f"{links} link(s) or image(s) removed from this message"] if links else [])
                if notes:
                    turn["screened"] = "; ".join(notes)

                theirs = last[other]
                within = theirs is not None and (theirs <= caps[side] if side == "homeowner" else theirs >= caps[side])
                if move["accept"] and within:
                    turn.update(price=theirs, agreed=True)
                else:
                    asked = caps[side] if move["accept"] and theirs is not None else move["price"]
                    price, note = _clamp(side, asked, last[side], caps[side])
                    if move["accept"] and theirs is not None:        # it tried to accept past its own limit
                        word = "limit" if side == "homeowner" else "floor"
                        note = "; ".join(filter(None, [f"accept refused: ${theirs:,.0f} is past the {side}'s {word} "
                                                       f"${caps[side]:,.0f}", note]))
                    turn["price"] = price
                    if note:
                        turn["guardrail"] = note
                    crossed = last[other] is not None and (
                        price >= last[other] if side == "homeowner" else price <= last[other])
                    if crossed:
                        turn.update(price=last[other], agreed=True)
                        turn["guardrail"] = "; ".join(filter(None, [note, "offers crossed: settled at the "
                                                                           "other side's standing price"]))
                    why = _explain(side, round(move["price"]), turn["price"], theirs, caps[side],
                                   refused=bool(move["accept"] and theirs is not None), crossed=crossed)
                    if why:
                        turn["overridden"], turn["words_disagree"] = why
                last[side] = turn["price"]
                turns.append(turn)
                if turn.get("agreed"):
                    return _finish(turns, deal, pro, src)
        turns.append({"round": rounds, "side": "system", "price": None, "source": src,
                      "text": f"Round cap of {rounds} reached with no deal. A person decides next."})
        return turns
    except llm.NoModel as e:
        out = negotiate_script(card, pro, low, high, max_rounds=rounds)
        for t in out:
            t["source"] = f"scripted replay ({e.reason})"
        agreed = next((t for t in out if t.get("agreed")), None)
        if agreed and budget and agreed["price"] > budget:        # the script doesn't know the budget
            agreed.pop("agreed")
            agreed["guardrail"] = f"above the homeowner's remembered budget ${budget:,.0f}"
            out.append({"round": agreed["round"], "side": "system", "price": None, "source": out[0]["source"],
                        "text": f"The pro's ${agreed['price']:,} is above the homeowner's remembered budget of "
                                f"${budget:,.0f}, so the homeowner agent did not accept. A person decides next: "
                                "raise the budget or try another pro."})
            return out
        return _finish(out, deal, pro, out[0]["source"]) if agreed else out


def _finish(turns: list[dict], deal: Deal, pro: Pro, src: str) -> list[dict]:
    agreed = next(t for t in turns if t.get("agreed"))
    final = deal.model_copy(update={"price": agreed["price"], "approved_by_human": False})
    agreed["deal"] = final.model_dump()
    ok, msg = license_check(agreed["price"], pro.licensed_roc)
    if not ok:
        turns.append({"round": agreed["round"], "side": "system", "price": None, "source": src,
                      "text": f"{msg} The deposit stays locked; renegotiate with a licensed pro."})
    return turns
