"""A hard cap on API spending, checked in code before every live model call (Ch. 7 cost control).

    r = budget.reserve(worst_case_usd)     # raises budget.Exceeded; the caller falls back to offline mode
    budget.settle(r, actual_usd)           # after the call: replace the reservation with the real cost

How it stays a cap and not an estimate:
- The worst case is charged before the call and corrected after, under a file lock, so concurrent calls can't each
  see the same room. A call that fails or crashes keeps its reservation, because it may still have been billed.
- The ledger is a file per UTC day (state/spend_YYYY-MM-DD.json), so restarting the app doesn't reset it.
- It fails closed: an unreadable ledger or a bad setting means no live calls or the default cap, never no cap.
- Two limits: the whole app per day (FIXFAIR_DAILY_USD, default $1.00) and one client per day (FIXFAIR_CLIENT_USD,
  default $0.10). 0 turns live calls off.

Limits of this control: a guest who reloads gets a new client id, so for guests only the daily cap binds. The ledger is
on local disk, so a host that wipes its disk, or runs two copies, needs a shared store. Prices come from llm.PRICES.
Set a spend limit on the OpenAI project too; that is the backstop outside this code.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import math
import os
import uuid
from datetime import datetime, timezone

DEFAULTS = {"FIXFAIR_DAILY_USD": 1.00, "FIXFAIR_CLIENT_USD": 0.10}
_client: contextvars.ContextVar[str] = contextvars.ContextVar("fixfair_client", default="unknown")


class Exceeded(Exception):
    """The cap would be passed, or the ledger can't be trusted. The message is safe to show."""


def set_client(client_id: str) -> None:
    """Who is spending: set once per page run (app.py) or per MCP server. Stored hashed."""
    _client.set(client_id)


def client_key() -> str:
    return hashlib.sha256(_client.get().encode()).hexdigest()[:12]


def limit(name: str) -> float:
    """A dollar limit from the environment. Anything that isn't a finite number >= 0 means the default."""
    try:
        v = float(os.environ.get(name, DEFAULTS[name]))
    except ValueError:
        return DEFAULTS[name]
    return v if math.isfinite(v) and v >= 0 else DEFAULTS[name]


def _path():
    from app.shared import memory

    return memory.state_dir() / f"spend_{datetime.now(timezone.utc):%Y-%m-%d}.json"


def _load(path) -> dict:
    if not path.exists():
        return {"total": 0.0, "clients": {}, "calls": 0, "blocked": 0}
    try:
        d = json.loads(path.read_text())
        nums = [d["total"], *d["clients"].values()]
        if not all(isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in nums):
            raise ValueError
        return {"calls": 0, "blocked": 0, **d}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise Exceeded("the spend ledger can't be read, so live calls are off") from None


def reserve(usd: float) -> dict:
    from app.shared import memory

    if not (math.isfinite(usd) and usd >= 0):
        raise Exceeded("the cost of this call can't be estimated")
    with memory.locked("spend"):
        path, who = _path(), client_key()
        d = _load(path)
        mine = d["clients"].get(who, 0.0)
        why = ("the app's daily budget is used up" if d["total"] + usd > limit("FIXFAIR_DAILY_USD") else
               "this session's budget is used up" if mine + usd > limit("FIXFAIR_CLIENT_USD") else "")
        if why:
            d["blocked"] += 1
        else:
            d["total"] += usd
            d["clients"][who] = mine + usd
            d["calls"] += 1
        memory.write_json_atomic(path, d)
    if why:
        raise Exceeded(why)
    return {"id": uuid.uuid4().hex, "usd": usd, "client": who, "path": path}


def settle(reservation: dict, actual_usd: float) -> None:
    """Swap the reservation for the real cost, in the ledger of the day it was made."""
    from app.shared import memory

    if not (math.isfinite(actual_usd) and actual_usd >= 0):
        return                                                # keep the worst case
    diff = actual_usd - reservation["usd"]
    with memory.locked("spend"):
        d = _load(reservation["path"])
        d["total"] = max(0.0, d["total"] + diff)
        d["clients"][reservation["client"]] = max(0.0, d["clients"].get(reservation["client"], 0.0) + diff)
        memory.write_json_atomic(reservation["path"], d)


def status() -> dict:
    """Today's numbers for the page: spent, cap, left, calls, blocked, and what this client spent."""
    cap = limit("FIXFAIR_DAILY_USD")
    try:
        d = _load(_path())
    except Exceeded as e:
        return {"ok": False, "reason": str(e), "cap": cap}
    return {"ok": True, "spent": d["total"], "cap": cap, "left": max(0.0, cap - d["total"]), "calls": d["calls"],
            "blocked": d["blocked"], "mine": d["clients"].get(client_key(), 0.0),
            "client_cap": limit("FIXFAIR_CLIENT_USD")}
