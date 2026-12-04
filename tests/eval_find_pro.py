"""Score Find a Pro + Fair Price (issue #3).

    python tests/eval_find_pro.py                 # uses the bge model if cached, else the TF-IDF stand-in
    FIXFAIR_EMBED=tfidf python tests/eval_find_pro.py

1. Search: each gold job's homeowner sentence is the query (no trade filter, no hint). A hit is a pro in the
   gold trade. Reports top-1 accuracy and precision@3 for BM25 alone, embeddings alone and the hybrid.
   Nothing in the search was tuned on these jobs, so dev and holdout are pooled; the hybrid is also reported
   per split as a check.
2. Fair price: leave-one-out over data/past_jobs.json. Each past job is priced from the other 59, and we check
   whether its real price is within 10% of the range. Compared with the old stub (every job in the same trade),
   on all jobs and on just the jobs where the RAG version gives a range.
   rag_hours_adjusted is an experiment we did not ship: each comparable's labor is rescaled to the job's hours
   (parts + labor/hour x hours), using the job's real hours. It does not help on this data: hours barely vary
   within an issue, and most of the spread is parts cost.
Results go to tests/results_find_pro.csv.
"""
import csv
import sys
from pathlib import Path
from statistics import median, quantiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import find_pro as fp                  # noqa: E402
from app.shared import data                               # noqa: E402
from app.shared.schemas import JobCard                    # noqa: E402


def search_eval(pros):
    gold = [g for g in data.gold_jobs() if g["trade"] != "unknown"]
    out = {}
    for mode in ("bm25", "dense", "hybrid"):
        top1 = p3 = 0
        for g in gold:
            hits = fp.hybrid_search(g["sentence"], pros, k=3, mode=mode)
            top1 += hits[0].pro.trade == g["trade"]
            p3 += sum(m.pro.trade == g["trade"] for m in hits) / 3
        out[mode] = (top1 / len(gold), p3 / len(gold), len(gold))
    for split in ("dev", "holdout"):
        sub = [g for g in gold if g.get("split") == split]
        hits = [fp.hybrid_search(g["sentence"], pros, k=3) for g in sub]
        out[f"hybrid_{split}"] = (sum(h[0].pro.trade == g["trade"] for h, g in zip(hits, sub)) / len(sub),
                                  sum(sum(m.pro.trade == g["trade"] for m in h) / 3 for h, g in zip(hits, sub))
                                  / len(sub), len(sub))
    return out


def stub_range(card, past):
    comps = [j for j in past if j.trade == card.trade]
    if len(comps) < 2:
        return None
    prices = sorted(j.final_price for j in comps)
    q = quantiles(prices, n=4) if len(prices) >= 4 else [prices[0], prices[-1]]
    return q[0], q[-1]


def hours_adjusted_range(card, past, hours):
    """The experiment: rescale each comparable's labor to this job's hours, keep its parts."""
    raw = {r["job_id"]: r for r in data.raw("past_jobs")}
    comps = fp.retrieve_comparables(card, past)
    if len(comps) < 2:
        return None
    prices = sorted(raw[j.job_id]["parts_cost"] + raw[j.job_id]["labor_cost"] / raw[j.job_id]["hours"] * hours
                    for j, _ in comps)
    q = quantiles(prices, n=4) if len(prices) >= 4 else [prices[0], prices[-1]]
    return q[0], q[-1]


def price_eval(past):
    hours = {r["job_id"]: r["hours"] for r in data.raw("past_jobs")}
    res = {"rag": [], "stub": [], "rag_hours_adjusted": []}
    for j in past:
        rest = [x for x in past if x.job_id != j.job_id]
        card = JobCard(job_id=j.job_id, description="", zip_code=j.zip_code, trade=j.trade, issue=j.issue,
                       severity="routine", est_hours=1, parts=[], safety_flags=[])
        pr = fp.price_range(card, rest)
        res["rag"].append((j, (pr.low, pr.high) if pr else None))
        res["stub"].append((j, stub_range(card, rest)))
        res["rag_hours_adjusted"].append((j, hours_adjusted_range(card, rest, hours[j.job_id])))
    covered = {j.job_id for j, r in res["rag"] if r}
    res["stub_same_jobs"] = [(j, r) for j, r in res["stub"] if j.job_id in covered]   # apples to apples
    summary = {}
    for name, rows in res.items():
        given = [(j, r) for j, r in rows if r]
        # a 2-point range always misses a third price outside it; count "within 10%" as the practical test
        inside = sum(r[0] * 0.9 <= j.final_price <= r[1] * 1.1 for j, r in given)
        widths = [(r[1] - r[0]) / max(j.final_price, 1) for j, r in given]
        summary[name] = {"ranges_given": len(given), "of": len(rows), "within_10pct": inside / max(len(given), 1),
                         "median_width_vs_price": median(widths) if widths else 0}
    return summary


if __name__ == "__main__":
    pros, past = data.pros(), data.past_jobs()
    print(f"Embedding backend: {fp.embed_backend()}")
    s = search_eval(pros)
    print("\nSearch (gold sentences, trade of the returned pros)")
    for mode, (t1, p3, n) in s.items():
        print(f"  {mode:7s} top-1 {t1:.0%}   precision@3 {p3:.0%}   (n={n})")
    p = price_eval(past)
    print("\nFair price, leave-one-out over past jobs")
    for name, m in p.items():
        print(f"  {name:18s} ranges {m['ranges_given']}/{m['of']}   real price within 10% of range "
              f"{m['within_10pct']:.0%}   median width {m['median_width_vs_price']:.0%} of the price")
    with open(ROOT / "tests" / "results_find_pro.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["backend", "part", "method", "metric", "value"])
        for mode, (t1, p3, n) in s.items():
            w.writerow([fp.embed_backend(), "search", mode, "top1", f"{t1:.3f}"])
            w.writerow([fp.embed_backend(), "search", mode, "precision_at_3", f"{p3:.3f}"])
        for name, m in p.items():
            for k in ("ranges_given", "within_10pct", "median_width_vs_price"):
                w.writerow([fp.embed_backend(), "price", name, k, f"{m[k]:.3f}" if isinstance(m[k], float) else m[k]])
