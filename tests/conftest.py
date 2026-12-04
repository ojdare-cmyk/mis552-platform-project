"""Shared test setup.

Tests run Find a Pro on the TF-IDF stand-in: fast, no model download, and it avoids loading torch after
scikit-learn in one process (that can segfault on macOS). tests/test_find_pro.py checks the bge model in a
separate process when it is cached.

Homeowner memory (app/shared/memory.py) writes to FIXFAIR_STATE_DIR; each test gets a fresh empty folder, so
tests never touch the repo's state/ folder or each other's memory.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["FIXFAIR_EMBED"] = "tfidf"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    """The suite can never spend money, even where a key is set. Tests that need live mode set a fake key."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def no_recordings(monkeypatch, tmp_path_factory):
    """Tests check the app's own logic, so they don't replay the live recordings in cache/ (those change what a page
    shows, for example the judge holding J06 back). tests/test_recorded_demo.py checks the recordings themselves."""
    from app.features import snap_scope
    from app.shared import llm

    empty = tmp_path_factory.mktemp("cache")
    monkeypatch.setattr(llm, "CACHE_DIR", empty)
    monkeypatch.setattr(snap_scope, "CACHE", empty / "snap_scope.json")


@pytest.fixture(autouse=True)
def fresh_memory(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("FIXFAIR_STATE_DIR", str(tmp_path_factory.mktemp("state")))
