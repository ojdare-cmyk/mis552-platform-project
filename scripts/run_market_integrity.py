"""Run the Market integrity experiments once and save tests/results/market_integrity.json for the page.

    python scripts/run_market_integrity.py              # uses bge if cached (as the app does), else TF-IDF
    python scripts/run_market_integrity.py --seeds 5    # quicker

1. GEO attack: every pro x every heuristic strategy, rank before and after under each defense.
2. Signal dilution: every bio rewritten the same way; bio similarity and search quality before and after.
3. Cold-start cost of ranking on verified signals only.
4. Pricing agents: Q-learning sim, both conditions, N seeds each (about 2 seconds per run).
"""
import argparse
import json
import sys
import time
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import find_pro as fp, market_integrity as mi    # noqa: E402  (bge loads before sklearn)
from app.features import market_sim as ms                           # noqa: E402
from app.shared import data                                         # noqa: E402

OUT = ROOT / "tests" / "results" / "market_integrity.json"


def main(seeds: int):
    t0 = time.time()
    backend = fp.embed_backend()
    pros = data.pros()
    print(f"Embedding backend: {backend}")

    attacks = []
    for p in pros:
        if not mi.trade_queries(p.trade):
            continue
        for s in ("keywords", "authority", "statistics", "all"):
            r = mi.geo_attack(p, s, pros)
            attacks.append({"pro_id": p.pro_id, "trade": p.trade, "strategy": s, "flags": r["flags"],
                            "defenses": {d: {k: v[k] for k in ("mean_before", "mean_after", "lift", "top3_before",
                                                               "top3_after")} for d, v in r["defenses"].items()}})
    summary = {}
    for s in ("keywords", "authority", "statistics", "all"):
        rows = [a for a in attacks if a["strategy"] == s]
        summary[s] = {"flagged": sum(bool(a["flags"]) for a in rows), "n": len(rows),
                      **{d: {"mean_lift": mean(a["defenses"][d]["lift"] for a in rows),
                             "top3_gain": mean(a["defenses"][d]["top3_after"] - a["defenses"][d]["top3_before"]
                                               for a in rows),
                             "share_climbed": mean(a["defenses"][d]["lift"] > 0 for a in rows)}
                         for d in mi.DEFENSES}}
    print(f"GEO done ({time.time() - t0:.0f}s)")
    dil = mi.dilution(pros)
    cold = mi.cold_start_cost(pros)
    print(f"Dilution and cold start done ({time.time() - t0:.0f}s)")

    sims = []
    for cond in ms.CONDITIONS:
        for seed in range(seeds):
            sims.append(ms.run(cond, seed))
            print(f"  {cond} seed {seed}: ${sims[-1]['price_dollars']:.0f}  delta {sims[-1]['delta']:.2f}")
    sim_summary = {c: {"price_dollars": mean(r["price_dollars"] for r in sims if r["condition"] == c),
                       "delta": mean(r["delta"] for r in sims if r["condition"] == c),
                       "converged": sum(r["converged"] for r in sims if r["condition"] == c),
                       "n": sum(r["condition"] == c for r in sims)} for c in ms.CONDITIONS}

    OUT.write_text(json.dumps({"backend": backend, "geo": {"attacks": attacks, "summary": summary},
                               "dilution": dil, "cold_start": cold,
                               "pricing": {"benchmarks": ms.benchmarks(), "runs": sims, "summary": sim_summary,
                                           "params": {"alpha": ms.ALPHA, "beta": ms.BETA, "delta": ms.DELTA,
                                                      "grid": ms.M, "mu": ms.MU}}}, indent=1))
    print(f"Saved {OUT.relative_to(ROOT)} in {time.time() - t0:.0f}s")
    for s, v in summary.items():
        print(f"  {s:10s} flagged {v['flagged']}/{v['n']}  " + "  ".join(
            f"{d}: lift {v[d]['mean_lift']:+.1f} climbed {v[d]['share_climbed']:.0%}" for d in mi.DEFENSES))
    print(f"  similarity {dil['similarity_before']:.2f} -> {dil['similarity_after']:.2f}; specialist hit@3 today "
          f"{dil['today_before']['specialist_hit3']:.0%} -> {dil['today_after']['specialist_hit3']:.0%}")
    print(f"  cold start mean rank today {cold['today']:.1f}, verified-only {cold['verified']:.1f}")
    for c, v in sim_summary.items():
        print(f"  {c}: ${v['price_dollars']:.0f} delta {v['delta']:.2f} converged {v['converged']}/{v['n']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    main(ap.parse_args().seeds)
