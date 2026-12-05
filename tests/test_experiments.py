"""The two course-technique experiments (tests/eval_self_consistency.py, tests/eval_hyde.py), with a fake model.
No API key, no network; they never write to cache/.

    python -m pytest tests/test_experiments.py -q
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.shared import data, llm                                  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sc, hy = load("eval_self_consistency"), load("eval_hyde")


@pytest.mark.parametrize("labels,expected", [
    (["routine", "routine", "urgent"], ("routine", 2 / 3)),
    (["routine", "urgent"], ("urgent", 0.5)),                    # tie: the safer label wins
    (["diy_safe", "routine", "diy_safe", "routine", "emergency"], ("routine", 0.4)),
    (["diy_safe"] * 5, ("diy_safe", 1.0))])
def test_vote(labels, expected):
    assert sc.vote(labels) == expected


def test_self_consistency_samples_the_apps_own_request(monkeypatch):
    from app.features import safety_triage as st

    seen = []

    def fake(feature, messages, schema=None, temperature=0, **k):
        seen.append((feature, temperature, messages))
        label = "routine" if feature == "sc_labeler_greedy" or feature.endswith(("s1", "s2", "s3")) else "urgent"
        return llm.Result(parsed={"label": label, "reason": "r", "diy_tip": ""}, source="live")
    monkeypatch.setattr(llm, "call", fake)
    rows = sc.run(samples=5, temperature=0.8)
    gold = [g for g in data.gold_jobs() if not st._hazards(sc.gold_card(g))]
    assert len(rows) == len(gold) < len(data.gold_jobs())          # hard-rule cards are skipped, as in the app
    assert len(seen) == 6 * len(rows)
    assert {t for f, t, _ in seen if f == "sc_labeler_greedy"} == {0}
    assert {t for f, t, _ in seen if f != "sc_labeler_greedy"} == {0.8}
    assert seen[0][2] == st.labeler_messages(sc.gold_card(next(g for g in data.gold_jobs() if g["id"] == rows[0]["id"])))
    assert all(r["voted"] == "routine" and r["agreement"] == 0.6 for r in rows)
    s = sc.summary(rows)
    assert s["greedy accuracy"] == s["voted accuracy"] and s["cards where samples disagree"] == len(rows)


def test_hyde_scores_three_ways_through_the_apps_search(monkeypatch):
    def fake(feature, messages, schema=None, **k):
        assert feature == "hyde_profile" and "<homeowner_text>" in messages[1]["content"]
        return llm.Result(parsed={"profile": "plumbing Pat. Fixes leaks and drains. Completed jobs: drain clog."},
                          source="live")
    monkeypatch.setattr(llm, "call", fake)
    rows = hy.run(data.pros())
    assert len(rows) == sum(g["trade"] != "unknown" for g in data.gold_jobs())
    s = hy.summary(rows)
    assert set(s) == set(hy.MODES)
    # a profile that always says plumbing puts a plumber first for every job: right only for the plumbing jobs
    plumbing = sum(r["trade"] == "plumbing" for r in rows) / len(rows)
    assert s["hyde"]["top1"] == pytest.approx(plumbing)


@pytest.mark.parametrize("mod", [sc, hy])
def test_refuses_without_a_key_or_recordings_and_leaves_cache_alone(mod, monkeypatch, tmp_path, capsys):
    before = llm.CACHE_DIR
    monkeypatch.setattr(mod, "EXP_CACHE", tmp_path / "experiment_cache")
    monkeypatch.setattr(sys, "argv", [mod.__name__])
    monkeypatch.setattr(llm, "CACHE_DIR", before)
    assert mod.main() == 2 and "Nothing was scored" in capsys.readouterr().out
    assert llm.CACHE_DIR == tmp_path / "experiment_cache"           # pointed at the experiment folder, not cache/
