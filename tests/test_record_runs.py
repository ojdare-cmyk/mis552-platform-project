"""scripts/record_runs.py, end to end with a fake model: what it records must replay with no key.

A fake OpenAI client answers every structured-output schema with valid values and every agent turn with a final answer.
The recorder drives the pages with the "key" set; then the same pages run with no key and every model call must find a
recording. No real model, no network.

    python -m pytest tests/test_record_runs.py -q
"""
import importlib.util
import sys
import types
import typing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import snap_scope                     # noqa: E402
from app.shared import budget, llm                      # noqa: E402

spec = importlib.util.spec_from_file_location("record_runs", ROOT / "scripts" / "record_runs.py")
record_runs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(record_runs)


def _value(annotation):
    origin = typing.get_origin(annotation)
    if origin is typing.Literal:
        return typing.get_args(annotation)[0]
    if origin is list:
        return []
    return {str: "ok", float: 100.0, int: 1, bool: False}.get(annotation, "ok")


class FakeOpenAI:
    calls = 0

    def __init__(self, **kw):
        def send(**req):
            FakeOpenAI.calls += 1
            schema = req.get("response_format")
            parsed = schema(**{n: _value(f.annotation) for n, f in schema.model_fields.items()}) if schema else None
            msg = types.SimpleNamespace(content="Done.", parsed=parsed, tool_calls=None, refusal=None)
            use = types.SimpleNamespace(prompt_tokens=500, completion_tokens=50)
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=use)
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=send, parse=send))


@pytest.fixture
def recorder(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(snap_scope, "CACHE", tmp_path / "cache" / "snap_scope.json")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "50")
    monkeypatch.setenv("FIXFAIR_CLIENT_USD", "50")
    monkeypatch.setattr(record_runs, "JOBS", ["J01", "J06"])          # one routine job, one replacement: keeps it fast
    budget.set_client("test")
    FakeOpenAI.calls = 0
    return tmp_path


def test_what_the_recorder_records_replays_with_no_key(recorder, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-tests")
    problems = record_runs.drive(timeout=60)
    assert not problems, problems
    assert FakeOpenAI.calls > 20
    recorded = {p.stem for p in (recorder / "cache").glob("*.json")}
    assert {"triage_labeler", "triage_judge", "query_parser", "booking_plan", "booking_agent", "negotiation_homeowner",
            "negotiation_pro", "fair_price_explainer", "snap_scope"} <= recorded

    sent = FakeOpenAI.calls
    report = record_runs.measure_replay(timeout=60)                  # removes the key itself
    assert FakeOpenAI.calls == sent                                   # nothing went to the model
    assert report["misses"] == {}, report["misses"]
    assert sum(report["hits"].values()) > 20 and not report["problems"]


def test_a_changed_prompt_no_longer_replays(recorder, monkeypatch):
    """Why the script says to re-record after a prompt change."""
    from app.features import safety_triage

    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-tests")
    record_runs.drive(timeout=60)
    monkeypatch.setattr(safety_triage, "LABELER_PROMPT", safety_triage.LABELER_PROMPT + "\nBe brief.")
    report = record_runs.measure_replay(timeout=60)
    assert report["misses"].get("triage_labeler", 0) > 0


def test_refuses_to_record_without_a_key(monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["record_runs.py"])
    assert record_runs.main() == 2 and "Nothing was recorded" in capsys.readouterr().out
