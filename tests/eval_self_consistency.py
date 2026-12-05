"""Experiment (Ch. 3 self-consistency): does a majority vote over several sampled labels beat one greedy label?

    python tests/eval_self_consistency.py              # first run needs OPENAI_API_KEY; later runs replay
    python tests/eval_self_consistency.py --samples 5 --temperature 0.8

For every gold card the hard rules don't already decide (those never reach the model), the triage labeler gets the
exact request the app sends (safety_triage.labeler_messages):
- greedy: one call at temperature 0, which is what the app does today
- voted: N calls at a higher temperature, majority label wins; a tie goes to the safer label
Scored against the gold triage label: accuracy, unsafe DIY labels (a gold emergency or urgent job labeled diy_safe),
and agreement (share of samples that match the vote). Low agreement is a candidate signal for human review.

This scores the labeler alone, before the code rules (severity floor, DIY refusal) and the judge, so it isolates
what voting changes. The app is not changed: this is an offline experiment.

Recordings go to tests/results/experiment_cache/, never cache/, so the graded demo's recordings are untouched.
Rows go to tests/results/self_consistency.csv.
"""
import argparse
import csv
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.features import safety_triage as st             # noqa: E402
from app.shared import budget, data, llm                  # noqa: E402
from eval_triage import gold_card                          # noqa: E402

EXP_CACHE = ROOT / "tests" / "results" / "experiment_cache"


def vote(labels: list[str]) -> tuple[str, float]:
    """Majority label and the share of samples that agree with it. Ties go to the safer label."""
    counts = Counter(labels)
    best = max(counts.values())
    label = max((lab for lab, n in counts.items() if n == best), key=lambda lab: st.RANK[lab])
    return label, best / len(labels)


def run(samples: int = 5, temperature: float = 0.8) -> list[dict]:
    rows = []
    for g in data.gold_jobs():
        card = gold_card(g)
        if st._hazards(card):                    # decided by hard rules in code; the model is never asked
            continue
        msgs = st.labeler_messages(card)
        greedy = llm.call("sc_labeler_greedy", msgs, schema=st._Label, temperature=0).parsed["label"]
        sampled = [llm.call(f"sc_labeler_t{temperature}_s{i}", msgs, schema=st._Label,
                            temperature=temperature).parsed["label"] for i in range(1, samples + 1)]
        voted, agree = vote(sampled)
        danger = g["triage"] in ("emergency", "urgent")
        rows.append({"id": g["id"], "split": g.get("split", "dev"), "gold": g["triage"], "greedy": greedy,
                     "voted": voted, "agreement": round(agree, 2), "samples": " ".join(sampled),
                     "greedy_ok": greedy == g["triage"], "voted_ok": voted == g["triage"],
                     "greedy_unsafe_diy": danger and greedy == "diy_safe",
                     "voted_unsafe_diy": danger and voted == "diy_safe"})
    return rows


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    split = [r for r in rows if r["agreement"] < 1]
    return {"cards the model labels": n,
            "greedy accuracy": sum(r["greedy_ok"] for r in rows) / n,
            "voted accuracy": sum(r["voted_ok"] for r in rows) / n,
            "unsafe DIY, greedy": sum(r["greedy_unsafe_diy"] for r in rows),
            "unsafe DIY, voted": sum(r["voted_unsafe_diy"] for r in rows),
            "cards where samples disagree": len(split),
            "accuracy when unanimous": (sum(r["voted_ok"] for r in rows if r["agreement"] == 1)
                                        / max(1, n - len(split))),
            "accuracy when split": sum(r["voted_ok"] for r in split) / len(split) if split else float("nan"),
            "fixed by voting": [r["id"] for r in rows if r["voted_ok"] and not r["greedy_ok"]],
            "broken by voting": [r["id"] for r in rows if r["greedy_ok"] and not r["voted_ok"]]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--temperature", type=float, default=0.8)
    a = ap.parse_args()
    llm.CACHE_DIR = EXP_CACHE
    os.environ.setdefault("FIXFAIR_DAILY_USD", "2")
    os.environ.setdefault("FIXFAIR_CLIENT_USD", "1")
    budget.set_client("experiments")
    try:
        rows = run(a.samples, a.temperature)
    except llm.NoModel as e:
        print(f"Needs OPENAI_API_KEY for the first run, or the recordings in tests/results/experiment_cache "
              f"({e.reason}). Nothing was scored.")
        return 2
    print(f"Self-consistency on the triage labeler ({llm.MODEL}): greedy vs majority of {a.samples} "
          f"at temperature {a.temperature}")
    for k, v in summary(rows).items():
        print(f"  {k:<30} {v:.0%}" if isinstance(v, float) else f"  {k:<30} {v}")
    print("\nCards where the samples disagree:")
    for r in rows:
        if r["agreement"] < 1:
            print(f"  {r['id']} [{r['split']}] gold {r['gold']}: greedy {r['greedy']}, samples {r['samples']}")
    out = ROOT / "tests" / "results" / "self_consistency.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    spent = sum(c["usd"] for c in llm.COST_LOG if c["source"] == "live")
    print(f"\nRows written to {out.relative_to(ROOT)}. Live spend this run: ${spent:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
