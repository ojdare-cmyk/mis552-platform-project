"""Who is using FixFair, and whose data they may touch.

Three modes, set with FIXFAIR_AUTH:
    demo   (default) Local and graded mode. A sidebar switcher picks a synthetic demo homeowner (HO1, HO2). Never use
           it on a public URL: anyone could switch to any homeowner.
    guest  For a public demo with no sign-in setup. Each browser session gets its own random homeowner id (g_...),
           seeded with the demo memory, so visitors never see each other's memory, hold requests or audit rows.
           Guest files older than GUEST_TTL_HOURS are pruned.
    login  For a real deployment. Streamlit's built-in st.login (OpenID Connect: Google, Microsoft, Auth0...). The
           homeowner id is a salted hash of the identity provider's subject id (u_...), so no email ends up in a file
           name. Needs Authlib and an [auth] section in .streamlit/secrets.toml (see secrets.example.toml).

In guest and login mode the homeowner id comes only from the session or the identity token, never from a widget the
visitor controls, and every id is checked against a strict pattern before it touches a file path.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import time

MODES = ("demo", "guest", "login")
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
GUEST_TTL_HOURS = 24


class AuthConfigError(RuntimeError):
    """Login mode was asked for but is not configured."""


def mode() -> str:
    m = os.environ.get("FIXFAIR_AUTH", "demo").strip().lower()
    if m not in MODES:
        raise AuthConfigError(f"FIXFAIR_AUTH must be one of {', '.join(MODES)}, not {m!r}")
    return m


def valid_id(homeowner_id: str) -> str:
    """Raise unless the id is safe to use in a file name (no path separators, dots or spaces)."""
    if not isinstance(homeowner_id, str) or not ID_PATTERN.fullmatch(homeowner_id):
        raise ValueError(f"invalid homeowner id {homeowner_id!r}")
    return homeowner_id


def new_guest_id() -> str:
    return "g_" + secrets.token_hex(8)


def id_for_subject(subject: str) -> str:
    """Stable, non-reversible homeowner id for a signed-in user. The salt (FIXFAIR_ID_SALT) keeps ids from being
    guessable from a known email or subject."""
    salt = os.environ.get("FIXFAIR_ID_SALT", "fixfair-dev-salt")
    return "u_" + hashlib.sha256(f"{salt}:{subject}".encode()).hexdigest()[:20]


def seed_for(homeowner_id: str) -> str | None:
    """Which demo homeowner's memory a new id starts from: guests get the returning homeowner's demo memory so the
    demo shows memory working; signed-in users start empty."""
    if homeowner_id.startswith("g_"):
        return "HO1"
    if homeowner_id.startswith("u_"):
        return None
    return homeowner_id


def prune_guests(state_dir, ttl_hours: float = GUEST_TTL_HOURS) -> int:
    """Delete guest memory files untouched for ttl_hours. Returns how many were removed."""
    cutoff = time.time() - ttl_hours * 3600
    n = 0
    for p in state_dir.glob("memory_g_*.json"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
            n += 1
    return n


def login_configured() -> bool:
    """st.login needs Authlib and an [auth] section with the provider's settings in .streamlit/secrets.toml."""
    try:
        import authlib  # noqa: F401
        import streamlit as st

        return "auth" in st.secrets
    except Exception:
        return False
