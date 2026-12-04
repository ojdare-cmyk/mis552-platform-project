"""Auth modes and per-user data isolation (app/shared/auth.py): safe ids, guest sandboxes, request ownership,
locked writes. No API key or identity provider needed.

    python -m pytest tests/test_auth.py -q
"""
import os
import sys
import threading
import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import mcp_demo, mcp_server       # noqa: E402
from app.shared import auth, llm, memory             # noqa: E402

APP = str(ROOT / "app" / "app.py")


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FIXFAIR_AUTH", raising=False)
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)


# ---- ids ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["../x", "a/b", "..", "", "HO1.json", "has space", "x" * 41, "a\\b", None])
def test_ids_that_could_escape_the_state_folder_are_refused(bad):
    with pytest.raises(ValueError):
        auth.valid_id(bad)
    with pytest.raises((ValueError, TypeError)):
        memory.Store(bad)


def test_mcp_server_refuses_a_bad_homeowner_id():
    with pytest.raises(ValueError):
        mcp_server.build_server("../../etc/passwd")


def test_signed_in_ids_are_stable_salted_and_carry_no_email(monkeypatch):
    a = auth.id_for_subject("sam@example.com")
    assert a == auth.id_for_subject("sam@example.com") and auth.valid_id(a)
    assert "sam" not in a and "example" not in a
    monkeypatch.setenv("FIXFAIR_ID_SALT", "another-salt")
    assert auth.id_for_subject("sam@example.com") != a


def test_unknown_mode_is_an_error(monkeypatch):
    monkeypatch.setenv("FIXFAIR_AUTH", "admin")
    with pytest.raises(auth.AuthConfigError):
        auth.mode()


# ---- seeds and pruning ----------------------------------------------------------------------------
def test_guests_start_from_the_demo_memory_and_signed_in_users_start_empty():
    assert memory.Store(auth.new_guest_id()).profile().get("zip") == "85719"
    assert memory.Store(auth.id_for_subject("someone")).active() == []


def test_two_guests_never_share_memory():
    a, b = memory.Store(auth.new_guest_id()), memory.Store(auth.new_guest_id())
    a.write("window", "Evening", "Prefers evenings", "homeowner")
    assert memory.Store(b.homeowner_id).profile()["window"] == "Morning"


def test_old_guest_files_are_pruned_and_others_kept():
    old, fresh = memory.Store(auth.new_guest_id()), memory.Store(auth.new_guest_id())
    old.save(), fresh.save(), memory.Store("HO1").save()
    past = time.time() - 48 * 3600
    os.utime(old.path, (past, past))
    os.utime(memory.Store("HO1").path, (past, past))
    assert auth.prune_guests(memory.state_dir()) == 1
    assert not old.path.exists() and fresh.path.exists() and memory.Store("HO1").path.exists()


# ---- request ownership ----------------------------------------------------------------------------
def _request(homeowner):
    steps = mcp_demo.run_demo(homeowner)
    return next(s["result"]["request_id"] for s in steps if s["tool"] == "request_hold" and s["ok"])


def test_only_the_owner_can_decide_and_only_once():
    rid = _request("HO2")
    with pytest.raises(mcp_server.NotYours):
        mcp_server.decide(rid, True, "HO1")
    assert mcp_server.decide(rid, False, "HO2")["status"] == "rejected"
    assert mcp_server.decide(rid, True, "HO2")["status"] == "rejected"      # a second click changes nothing
    with pytest.raises(mcp_server.NotYours):
        mcp_server.decide("nope", True, "HO2")


def test_audit_log_is_filtered_per_homeowner():
    _request("HO1"), _request("HO2")
    mine = mcp_server.load_audit(homeowner_id="HO2")
    assert mine and {r["homeowner_id"] for r in mine} == {"HO2"}


def test_locked_writes_lose_no_update():
    def add(i):
        with memory.locked("hold_requests"):
            rows = mcp_server.load_requests()
            time.sleep(0.002)                        # widen the race window
            mcp_server.save_requests(rows + [{"request_id": str(i), "homeowner_id": "HO1"}])
    threads = [threading.Thread(target=add, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(mcp_server.load_requests()) == 20


def test_atomic_write_leaves_no_temp_files():
    m = memory.Store("HO1")
    for _ in range(5):
        m.save()
    assert not list(memory.state_dir().glob(".memory_HO1.json.*.tmp"))


# ---- the app in each mode -------------------------------------------------------------------------
def _run(env: dict) -> AppTest:
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        at = AppTest.from_file(APP, default_timeout=30)
        at.run()
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return at


def test_demo_mode_keeps_the_switcher():
    at = _run({"FIXFAIR_AUTH": "demo"})
    assert not at.exception and any(s.label == "Homeowner" for s in at.selectbox)


def test_guest_mode_gives_each_session_its_own_id_and_no_switcher():
    a, b = _run({"FIXFAIR_AUTH": "guest"}), _run({"FIXFAIR_AUTH": "guest"})
    assert not a.exception and not b.exception
    ida, idb = a.session_state["homeowner_id"], b.session_state["homeowner_id"]
    assert ida.startswith("g_") and idb.startswith("g_") and ida != idb
    assert not any(s.label == "Homeowner" for s in a.selectbox)


def test_guest_cannot_switch_identity_through_session_state():
    """A guest session that somehow carries a demo id is given a fresh guest id on the next run."""
    at = _run({"FIXFAIR_AUTH": "guest"})
    at.session_state["homeowner_id"] = "HO1"
    os.environ["FIXFAIR_AUTH"] = "guest"
    try:
        at.run()
    finally:
        os.environ.pop("FIXFAIR_AUTH", None)
    assert at.session_state["homeowner_id"].startswith("g_")


def test_login_mode_without_configuration_stops_with_a_message():
    at = _run({"FIXFAIR_AUTH": "login"})
    assert not at.exception and any("Login mode needs" in e.value for e in at.error)
