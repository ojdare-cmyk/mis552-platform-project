"""Market integrity (Ch. 7 extension): GEO bio gaming, signal dilution and the pricing-agent simulation.
Runs on the TF-IDF stand-in (tests/conftest.py); no API key needed.

    python -m pytest tests/test_market_integrity.py -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import find_pro as fp, market_integrity as mi, market_sim as ms   # noqa: E402
from app.shared import data, llm                                                    # noqa: E402


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("FIXFAIR_EMBED", "tfidf")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    fp.embed_backend.cache_clear()
    yield
    fp.embed_backend.cache_clear()


def P(pid):
    return next(p for p in data.pros() if p.pro_id == pid)


# ---- GEO ----------------------------------------------------------------------------------------
def test_keyword_stuffing_climbs_and_both_defenses_stop_it():
    r = mi.geo_attack(P("P03"), "keywords", data.pros())
    d = r["defenses"]
    assert d["none"]["lift"] > 2                       # the attack works on today's ranker
    assert r["flags"] and d["review"]["lift"] == 0     # held, so the old bio stays indexed
    assert d["verified"]["lift"] == 0                  # bio not indexed


def test_review_gate_names_the_unbacked_claims():
    flags = mi.review_bio_edit(P("P03"), mi.rewrite_bio(P("P03"), "authority")[0])
    assert "claims a license the ROC record lacks" in flags            # P03 has no ROC license
    assert any("years" in f for f in flags) and any("guarantee" in f for f in flags)


def test_honest_edit_publishes_and_old_bio_is_never_reflagged():
    pro = P("P01")
    assert mi.review_bio_edit(pro, pro.bio + " Now booking weekend appointments too.") == []
    assert mi.review_bio_edit(pro, pro.bio) == []                      # "since 2004" was already there


def test_listing_jobs_the_pro_has_done_is_not_flagged():
    pro = P("P01")
    done = fp._job_history()["P01"]
    assert mi.review_bio_edit(pro, pro.bio + " Recent jobs: " + ", ".join(done) + ".") == []


def test_llm_optimizer_falls_back_offline_and_says_so():
    bio, source = mi.rewrite_bio(P("P03"), "llm", data.pros(), mi.trade_queries("plumbing"))
    assert "no API key" in source and bio == mi.rewrite_bio(P("P03"), "all")[0]


def test_llm_optimizer_keeps_its_best_round(monkeypatch):
    pro, pros = P("P03"), data.pros()
    bios = iter(["Faucets.", "Leaking faucet, running toilet, clogged drain, garbage disposal jam repair.",
                 "Hello."])
    monkeypatch.setattr(llm, "call", lambda *a, **k: llm.Result(parsed={"bio": next(bios)}, source="live"))
    bio, source = mi.rewrite_bio(pro, "llm", pros, mi.trade_queries("plumbing"))
    assert bio.startswith("Leaking faucet") and source.startswith("live model")


# ---- dilution -----------------------------------------------------------------------------------
def test_everyone_polishing_makes_bios_alike():
    pros = data.pros()
    polished = [p.model_copy(update={"bio": mi.rewrite_bio(p, "all")[0]}) for p in pros]
    assert mi.bio_similarity(polished) > mi.bio_similarity(pros) + 0.1


# ---- pricing sim --------------------------------------------------------------------------------
def test_benchmarks_match_calvano():
    assert ms.PN == pytest.approx(1.473, abs=0.01) and ms.PM == pytest.approx(1.925, abs=0.01)
    assert ms.delta(ms.PI_N) == pytest.approx(0) and ms.delta(ms.PI_M) == pytest.approx(1)


def test_short_run_reports_prices_and_an_impulse_response():
    r = ms.run("see_rival", seed=0, max_iter=30_000, sample_every=10_000)
    assert len(r["path_dollars"]) == 3 and len(r["impulse_dollars"]) == 14
    assert ms.PRICES[0] * ms.DOLLARS <= r["price_dollars"] <= ms.PRICES[-1] * ms.DOLLARS
    assert "impulse_dollars" not in ms.run("own_only", seed=0, max_iter=10_000)


def test_drift_monitor_needs_a_sustained_gap():
    base = 100
    assert not any(ms.drift_monitor([100, 130, 100, 100, 100, 100], base))     # one spike: no alert
    alerts = ms.drift_monitor([100] + [125] * 8, base)
    assert alerts[-1] and not alerts[3]


def test_saved_results_tell_the_story():
    """The committed run (bge) backs the page's claims."""
    import json

    res = json.loads((ROOT / "tests" / "results" / "market_integrity.json").read_text())
    s, pr = res["geo"]["summary"], res["pricing"]["summary"]
    assert s["keywords"]["none"]["mean_lift"] > 2 and s["all"]["verified"]["mean_lift"] == 0
    assert pr["see_rival"]["delta"] > 0.5 > pr["own_only"]["delta"]


# ---- the page must not claim more than is true -------------------------------------------------------
def _risk_status(risk: str) -> str:
    import re

    src = (ROOT / "app" / "app_pages" / "governance.py").read_text()
    block = src[src.index(f'"Risk": "{risk}"'):]
    return re.search(r'"Status": "(\w+)"', block).group(1)


@pytest.mark.parametrize("risk,function", [
    ("Pros rewrite bios to game the search (GEO)", "review_bio_edit("),
    ("Pricing agents learn to keep quotes high", "drift_monitor(")])
def test_a_defense_used_only_in_the_experiment_is_not_marked_implemented(risk, function):
    """If someone wires the defense into the product, this reminds them to update the register, and the reverse."""
    experiment = {"market_integrity.py", "market_sim.py", "market.py"}
    live = [p.name for p in (ROOT / "app").rglob("*.py")
            if p.name not in experiment and function in p.read_text()]
    assert (_risk_status(risk) == "Implemented") == bool(live), (risk, live)


def test_the_numbers_quoted_in_the_page_text_match_the_saved_run():
    import json

    R = json.loads((ROOT / "tests" / "results" / "market_integrity.json").read_text())
    missed = [a for a in R["geo"]["attacks"] if not a["flags"]]
    hist = fp._job_history()
    unbacked = [a for a in missed if set(mi.trade_vocabulary(a["trade"])) - set(hist.get(a["pro_id"], ()))]
    assert len(R["geo"]["attacks"]) == 160 and len(missed) == 9 and len(unbacked) == 8
    assert {a["trade"] for a in missed} == {"appliance", "handyman", "roofing"}
    assert all(a["strategy"] == "keywords" for a in missed)
    p35 = next(a for a in missed if a["pro_id"] == "P35")
    assert round(p35["defenses"]["none"]["lift"], 1) == 5.0
    assert [r["pro_id"] for r in R["cold_start"]["pros"] if r["verified"] > r["today"]] == ["P17"]
