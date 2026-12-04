"""Spend cap (app/shared/budget.py and llm.spend). A fake OpenAI client stands in for the model: nothing is sent.

    python -m pytest tests/test_budget.py -q
"""
import io
import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest
from pydantic import BaseModel
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import booking_agent, find_pro, mcp_server, negotiation, safety_triage, snap_scope  # noqa: E402
from app.shared import budget, data, llm                                                              # noqa: E402
from app.shared.schemas import Deal                                                                           # noqa: E402

MSGS = [{"role": "user", "content": "hi"}]


class Out(BaseModel):
    x: int


@pytest.fixture
def openai(monkeypatch, tmp_path):
    """A fake key and a fake client that counts calls. Set .fail or .usage to change what it does."""
    fake = types.SimpleNamespace(sent=[], init=[], fail=None, usage=(100, 50), parsed=None)

    class Client:
        def __init__(self, **kw):
            fake.init.append(kw)

            def send(**req):
                fake.sent.append(req)
                if fake.fail:
                    raise fake.fail
                msg = types.SimpleNamespace(content="ok", parsed=fake.parsed, tool_calls=None, refusal=None)
                use = types.SimpleNamespace(prompt_tokens=fake.usage[0], completion_tokens=fake.usage[1])
                return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=use)
            self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=send, parse=send))
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=Client))
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-tests")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(snap_scope, "_read_cache", dict)
    monkeypatch.setattr(snap_scope, "_write_cache", lambda *a: None)
    budget.set_client("tester")
    return fake


def card():
    return next(j for j in data.sample_jobs() if j.job_id == "J01")


# ---- the gateway -----------------------------------------------------------------------------------
def test_a_call_is_charged_its_real_cost_and_has_an_output_limit(openai):
    llm.call("t", MSGS)
    assert budget.status()["spent"] == pytest.approx(llm.cost_usd({"input": 100, "output": 50}))
    assert openai.sent[0]["max_completion_tokens"] == llm.MAX_OUTPUT_TOKENS and openai.init[0]["max_retries"] == 0


def test_over_the_daily_cap_nothing_is_sent(openai, monkeypatch):
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0")
    with pytest.raises(llm.BudgetExceeded, match="daily"):
        llm.call("t", MSGS)
    assert not openai.sent and budget.status()["blocked"] == 1


def test_one_client_at_its_cap_does_not_stop_another(openai, monkeypatch):
    monkeypatch.setenv("FIXFAIR_CLIENT_USD", "0.01")
    budget.reserve(0.01)
    with pytest.raises(llm.BudgetExceeded, match="session"):
        llm.call("t", MSGS)
    budget.set_client("someone else")
    assert llm.call("t", MSGS).source == "live"


def test_recordings_still_replay_past_the_cap(openai, monkeypatch):
    llm.call("t", MSGS)
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0")
    assert llm.call("t", MSGS).source == "cached" and len(openai.sent) == 1


def test_the_cap_survives_a_restart_and_keeps_failed_calls(openai):
    openai.fail = TimeoutError()
    with pytest.raises(llm.ModelFailed):
        llm.call("t", MSGS)
    held = budget.status()["spent"]
    assert held > llm.cost_usd({"input": 0, "output": llm.MAX_OUTPUT_TOKENS}) * 0.99     # may have been billed
    llm.COST_LOG.clear()                                                                # a restart loses this...
    assert budget.status()["spent"] == held                                             # ...but not the ledger


def test_worst_case_is_never_below_the_real_request():
    """Bytes bound tokens from above, including non-English text and the schema."""
    seen = []
    real = budget.reserve
    try:
        budget.reserve = lambda usd: seen.append(usd) or {"usd": usd, "client": "x", "path": None}
        text = "¿Se habla español? 水漏れ" * 50
        resp = types.SimpleNamespace(usage=None)
        llm.spend({"model": llm.MODEL, "messages": [{"role": "user", "content": text}], "response_format": Out},
                  lambda r: resp)
    finally:
        budget.reserve = real
    assert seen[0] >= llm.cost_usd({"input": len(text.encode()), "output": llm.MAX_OUTPUT_TOKENS})


def test_unlisted_model_is_refused_not_priced_as_a_cheap_one(openai):
    with pytest.raises(llm.BudgetExceeded, match="no price"):
        llm.call("t", MSGS, model="some-expensive-model")
    assert not openai.sent


# ---- fails closed -----------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["abc", "-5", "nan", "inf", ""])
def test_a_bad_setting_means_the_default_cap(monkeypatch, bad):
    monkeypatch.setenv("FIXFAIR_DAILY_USD", bad)
    assert budget.limit("FIXFAIR_DAILY_USD") == 1.00


@pytest.mark.parametrize("junk", ["not json", "[]", '{"total": "x", "clients": {}}', '{"total": -9, "clients": {}}',
                                  '{"total": NaN, "clients": {}}'])
def test_an_unreadable_ledger_stops_live_calls(openai, junk):
    budget._path().write_text(junk)
    with pytest.raises(llm.BudgetExceeded, match="ledger"):
        llm.call("t", MSGS)
    assert not openai.sent and not budget.status()["ok"]


def test_concurrent_calls_cannot_pass_the_cap(monkeypatch):
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0.10")
    monkeypatch.setenv("FIXFAIR_CLIENT_USD", "1")
    real_load = budget._load

    def slow_load(path):                       # widen the gap between reading and writing the ledger
        d = real_load(path)
        time.sleep(0.005)
        return d
    monkeypatch.setattr(budget, "_load", slow_load)
    ok = []

    def go():
        try:
            ok.append(budget.reserve(0.03))
        except budget.Exceeded:
            pass
    ts = [threading.Thread(target=go) for _ in range(25)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(ok) == 3 and budget.status()["spent"] == pytest.approx(0.09)


# ---- every feature falls back, and says why --------------------------------------------------------
def test_the_vision_call_is_capped_too(openai, monkeypatch):
    from PIL import Image
    buf = io.BytesIO()
    Image.effect_noise((600, 600), 90).convert("RGB").save(buf, "JPEG")
    openai.fail = TimeoutError()
    snap_scope.scope(buf.getvalue(), "kitchen sink drips", "85719")
    assert len(openai.sent) == 1
    assert budget.status()["spent"] >= llm.cost_usd({"input": llm.IMAGE_TOKENS, "output": 0})     # photo reserved
    assert budget.status()["spent"] < 0.02                                                       # not its base64 text
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0")
    c = snap_scope.scope(buf.getvalue(), "kitchen sink drips", "85719")
    assert len(openai.sent) == 1 and "daily budget" in c.source


def test_every_feature_falls_back_and_names_the_budget(openai, monkeypatch):
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0")
    c, pro = card(), next(p for p in data.pros() if p.pro_id == "P15")
    pr = find_pro.price_range(c, data.past_jobs())
    sources = [safety_triage.triage(c).source, find_pro.explain_range(c, pr, data.past_jobs())["source"],
               booking_agent.run(c, booking_agent.plan(c, emergency=False), emergency=False)[0].source,
               negotiation.negotiate(Deal(job_id="J01", pro_id="P15", price=0, scope=c.issue, when="Sat"), 320,
                                     ceiling=346, card=c, pro=pro)[0]["source"]]
    assert all("daily budget" in s for s in sources), sources
    assert safety_triage.parse_query("leaky sink 85719")["trade"] == "plumbing" and not openai.sent


def test_a_failed_model_call_falls_back_instead_of_crashing(openai):
    openai.fail = ConnectionError()
    assert "failed" in safety_triage.triage(card()).source


# ---- outside agents --------------------------------------------------------------------------------
def test_reconnecting_does_not_reset_the_hourly_limit(monkeypatch):
    monkeypatch.setattr(mcp_server, "MAX_CALLS_PER_HOUR", 8)
    import asyncio
    from mcp import Client

    async def prefs(n):
        out = []
        async with Client(mcp_server.build_server("HO1")) as c:
            for _ in range(n):
                out.append(not (await c.call_tool("get_preferences", {})).is_error)
        return out
    assert asyncio.run(prefs(5)) == [True] * 5
    assert asyncio.run(prefs(5)) == [True] * 3 + [False] * 2          # a new session, same homeowner
    assert len(mcp_server.load_audit(homeowner_id="HO1")) == 8        # the flood isn't logged


def test_outside_agent_spend_counts_against_the_homeowner_across_sessions(openai):
    import asyncio
    from mcp import Client

    async def scope():
        async with Client(mcp_server.build_server("HO2")) as c:
            await c.call_tool("scope_job", {"description": "kitchen sink drips", "zip_code": "85719"})
    asyncio.run(scope()), asyncio.run(scope())
    clients = json.loads(budget._path().read_text())["clients"]
    budget.set_client("mcp:HO2")
    assert list(clients) == [budget.client_key()] and openai.sent


# ---- the app ---------------------------------------------------------------------------------------
def test_sidebar_says_when_the_budget_is_reached(openai, monkeypatch):
    monkeypatch.setenv("FIXFAIR_DAILY_USD", "0")
    at = AppTest.from_file(str(ROOT / "app" / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception and any("Budget reached" in m.value for m in at.markdown)
    at.switch_page("app_pages/governance.py").run()
    assert not at.exception and any(m.label == "Daily cap" for m in at.metric)


def test_an_unreadable_tool_call_falls_back_and_names_the_reason(openai, monkeypatch):
    real = llm._send

    def bad(*a):
        real(*a)                                  # sent and charged, then the reply can't be parsed
        raise json.JSONDecodeError("x", "{", 0)
    monkeypatch.setattr(llm, "_send", bad)
    with pytest.raises(llm.ModelFailed) as e:
        llm.call("t", MSGS)
    assert "JSONDecodeError" in e.value.reason and budget.status()["spent"] > 0


def test_a_send_error_is_explained_by_spend_itself(openai):
    """spend() is also Snap & Scope's path, so it has to explain errors without help from call()."""
    def boom(req):
        raise TimeoutError()
    with pytest.raises(llm.ModelFailed, match="TimeoutError"):
        llm.spend({"model": llm.MODEL, "messages": MSGS}, boom)


def test_there_is_one_modelfailed_and_it_carries_the_reason():
    assert llm.ModelFailed("why").reason == "why" and issubclass(llm.ModelFailed, (llm.NoModel, RuntimeError))
