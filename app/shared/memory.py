"""Homeowner memory: one store that every feature reads and writes (brief section 7: "features share a backbone,
a memory"). Long-term memory in the style of the Chapter 5 lab, with the controls current assistants ship.

What it holds (one homeowner per file, state/<homeowner_id>.json, a mock over local files):
    preferences  zip, budget, day, window, licensed_only, avoid_pro
    history      booked_pro (from a booking hold), deal (from a deposit the homeowner approved)

Who may write, and how (the write policy is the safeguard):
    homeowner   the homeowner's own click ("Remember these")              -> active
    platform    events our code verified (a slot hold, an approved deposit) -> active
    agent       an LLM agent proposes a memory (remember_preference tool) -> pending until the homeowner confirms
    anything else (pro bios, negotiation messages, tool results)          -> rejected, never stored
Every value is validated against a fixed schema (keys, types, ranges, known pro ids), text is redacted for PII,
and instruction-like text is rejected. This is the defense against memory poisoning (OWASP's agentic AI threat
list): a line hidden in a pro's bio or a counterparty's message must never become a "preference" that steers a
later session. Every attempt, accepted or not, goes to the audit log.

Readers: Find a Pro (default ZIP, a small boost for pros the homeowner booked before, avoid list), the
homeowner negotiation agent (budget can only lower its limit, never raise it), and the booking agent (memory
goes into its context, delimited).
The homeowner can see, confirm, delete, pause or clear everything (the memory panel in the sidebar).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

from app.shared.governance import redact, sanitize_markdown, screen_untrusted

ROOT = Path(__file__).resolve().parents[2]
TRUSTED = {"homeowner", "platform"}
PROPOSERS = {"agent"}
DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Weekend", "Weekday"}
WINDOWS = {"Morning", "Afternoon", "Evening"}
PREF_KEYS = {"zip", "budget", "day", "window", "licensed_only", "avoid_pro"}
HISTORY_KEYS = {"booked_pro", "deal"}
BOOST = 0.0015         # search boost for a pro the homeowner booked before: a tie-breaker, not an override.
                       # 0.006 put a past plumber above two pros who had done the exact job (choice narrowing);
                       # at 0.0015 booked pros gain 1 of 99 top-3 slots on the gold searches and new pros lose none.


class MemoryItem(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    key: str
    value: str | float | bool
    text: str
    source: str
    status: str = "active"            # active | pending
    created: str = Field(default_factory=lambda: date.today().isoformat())
    detail: dict = Field(default_factory=dict)


def state_dir() -> Path:
    d = Path(os.environ.get("FIXFAIR_STATE_DIR", ROOT / "state"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json_atomic(path: Path, payload) -> None:
    """Write to a temp file in the same folder, then rename over the target: a crash or a second visitor never
    leaves a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(payload, f, indent=1)
    os.replace(tmp, path)


@contextmanager
def locked(name: str):
    """Exclusive lock for a read-modify-write on a shared state file (hold requests, the audit log), so two
    sessions writing at once can't lose each other's update."""
    with open(state_dir() / f".{name}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def homeowners() -> list[dict]:
    """Synthetic demo homeowners (data/homeowners.json): one returning with a memory, one new."""
    return json.loads((ROOT / "data" / "homeowners.json").read_text())["homeowners"]


class Store:
    def __init__(self, homeowner_id: str):
        from app.shared.auth import valid_id

        self.homeowner_id = valid_id(homeowner_id)          # never a path: letters, digits, _ and - only
        self.path = state_dir() / f"memory_{self.homeowner_id}.json"
        if self.path.exists():
            raw = json.loads(self.path.read_text())
        else:
            raw = self._seed()
        self.items = [MemoryItem(**i) for i in raw.get("items", [])]
        self.audit: list[dict] = raw.get("audit", [])
        self.paused: bool = raw.get("paused", False)

    def _seed(self) -> dict:
        from app.shared.auth import seed_for

        seed = seed_for(self.homeowner_id)
        h = next((h for h in homeowners() if h["homeowner_id"] == seed), {"memory": []})
        return {"items": [dict(i, source=i.get("source", "homeowner")) for i in h["memory"]], "audit": [],
                "paused": False}

    def save(self) -> None:
        write_json_atomic(self.path, {"items": [i.model_dump() for i in self.items], "audit": self.audit[-200:],
                                      "paused": self.paused})

    # ---- write policy ----------------------------------------------------------------------------
    def _validate(self, key: str, value) -> tuple[object, str | None]:
        from app.shared import data

        if key not in PREF_KEYS | HISTORY_KEYS:
            return value, f"unknown key {key!r}"
        try:
            if key == "zip":
                value = str(value).strip()
                return value, None if re.fullmatch(r"85\d{3}", value) else "not a Tucson ZIP"
            if key == "budget":
                value = float(str(value).replace("$", "").replace(",", ""))
                return value, None if 50 <= value <= 20000 else "budget outside $50 to $20,000"
            if key == "day":
                return value, None if value in DAYS else "unknown day"
            if key == "window":
                return value, None if value in WINDOWS else "unknown time window"
            if key == "licensed_only":
                return bool(value), None
            if key in ("avoid_pro", "booked_pro", "deal"):
                ids = {p.pro_id for p in data.pros()}
                return value, None if value in ids else "unknown pro id"
        except (TypeError, ValueError):
            return value, f"bad value for {key}"
        return value, None

    def write(self, key: str, value, text: str, source: str, detail: dict | None = None) -> dict:
        """Apply the write policy. Returns the audit row {key, value, source, result, reason}."""
        row = {"key": key, "value": value, "source": source, "when": date.today().isoformat()}

        def done(result: str, reason: str = "") -> dict:
            row.update(result=result, reason=reason)
            self.audit.append(row)
            self.save()
            return row

        if self.paused:
            return done("rejected", "memory is paused by the homeowner")
        if source not in TRUSTED | PROPOSERS:
            return done("rejected", f"{source} is not allowed to write memory")
        value, err = self._validate(key, value)
        if err:
            return done("rejected", err)
        clean, links = sanitize_markdown(redact(text or ""))
        clean = clean[:160]
        kept, removed = screen_untrusted(clean)
        if removed or (isinstance(value, str) and screen_untrusted(value)[1]):
            return done("rejected", "instruction-like text")
        if links and source not in TRUSTED:
            return done("rejected", "contains a link or image")
        status = "active" if source in TRUSTED else "pending"
        if key in PREF_KEYS:                      # one value per preference (avoid_pro can hold several)
            self.items = [i for i in self.items
                          if not (i.key == key and (key != "avoid_pro" or i.value == value) and i.status == status)]
        elif any(i.key == key and i.detail.get("job_id") == (detail or {}).get("job_id") and i.value == value
                 for i in self.items):
            return done("duplicate", "already remembered")
        self.items.append(MemoryItem(key=key, value=value, text=kept, source=source, status=status,
                                     detail=detail or {}))
        return done(status)

    def confirm(self, item_id: str) -> None:
        item = next(i for i in self.items if i.id == item_id)
        self.items = [i for i in self.items if not (i.key == item.key and i.key in PREF_KEYS - {"avoid_pro"}
                                                    and i.status == "active")]
        item.status = "active"
        self.audit.append({"key": item.key, "value": item.value, "source": "homeowner", "result": "confirmed",
                           "reason": f"confirmed a proposal from {item.source}", "when": date.today().isoformat()})
        self.save()

    def forget(self, item_id: str) -> None:
        self.items = [i for i in self.items if i.id != item_id]
        self.save()

    def clear(self) -> None:
        self.items = []
        self.audit.append({"key": "*", "value": "", "source": "homeowner", "result": "cleared", "reason": "",
                           "when": date.today().isoformat()})
        self.save()

    def reset(self) -> None:
        """Back to the demo seed (for rehearsals)."""
        raw = self._seed()
        self.items = [MemoryItem(**i) for i in raw["items"]]
        self.audit, self.paused = [], False
        self.save()

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.save()

    # ---- reads ---------------------------------------------------------------------------------
    def active(self) -> list[MemoryItem]:
        return [] if self.paused else [i for i in self.items if i.status == "active"]

    def pending(self) -> list[MemoryItem]:
        return [i for i in self.items if i.status == "pending"]

    def profile(self) -> dict:
        """Active memory as plain values: {zip, budget, day, window, licensed_only, avoid: set, booked: {pro_id: text}}."""
        out: dict = {"avoid": set(), "booked": {}}
        for i in self.active():
            if i.key == "avoid_pro":
                out["avoid"].add(i.value)
            elif i.key in ("booked_pro", "deal"):
                out["booked"][i.value] = i.text
            else:
                out[i.key] = i.value
        return out

    def context_block(self) -> str:
        """What the booking agent is told, one fact per line (the caller wraps it in delimiters)."""
        return "\n".join(f"- {i.text}" for i in self.active()) or "(nothing remembered)"


def personalize(matches: list, profile: dict) -> list:
    """Find a Pro reader: drop avoided pros, give pros the homeowner booked before a small boost, say why.
    Re-sorts the hybrid order; the boost only breaks near-ties, so relevance still leads."""
    out = []
    for m in matches:
        if m.pro.pro_id in profile.get("avoid", set()):
            continue
        if m.pro.pro_id in profile.get("booked", {}):
            m.score += BOOST
            m.why = f"you booked them before ({profile['booked'][m.pro.pro_id]}); " + m.why
        out.append(m)
    return sorted(out, key=lambda m: -m.score)


def budget_from_filter(text: str) -> float | None:
    """'Up to $600' (parse_query) -> 600."""
    m = re.search(r"\$?([\d,]+)", text or "")
    return float(m.group(1).replace(",", "")) if m else None
