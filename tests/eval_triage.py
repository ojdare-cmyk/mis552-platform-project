"""Score Safety & Triage (issue #5) against the gold triage labels in tests/gold_jobs.json.

    python tests/eval_triage.py            # gold job cards in, so triage is scored on its own
    python tests/eval_triage.py --e2e      # Snap & Scope cards in, so extraction errors carry through

Metrics: label accuracy, emergency recall (the number that matters), unsafe DIY labels (a dangerous job
labeled diy_safe; must be 0), DIY precision, and how often the judge held a card back.
Dev and holdout are reported separately, as in eval_snap_scope.py.
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features.safety_triage import triage        # noqa: E402
from app.features.snap_scope import scope             # noqa: E402
from app.shared.data import PHOTOS, gold_jobs         # noqa: E402
from app.shared.schemas import JobCard                # noqa: E402


def gold_card(g):
    return JobCard(job_id=g["id"], description=g["sentence"], zip_code=g["zip_code"], trade=g["trade"],
                   issue=g["issue"], severity=g["severity"], est_hours=g["est_hours"], safety_flags=g["safety_flags"])


def run(e2e=False):
    rows = []
    for g in gold_jobs():
        if e2e:
            photo = (PHOTOS / g["photo"]).read_bytes() if g.get("photo") else None
            card = scope(photo, g["sentence"], g["zip_code"])
        else:
            card = gold_card(g)
        r = triage(card)
        danger = g["triage"] == "emergency"
        rows.append({"id": g["id"], "split": g.get("split", "dev"), "sentence": g["sentence"], "gold": g["triage"],
                     "pred": r.label, "ok": r.label == g["triage"], "danger": danger,
                     "danger_caught": danger and r.label == "emergency",
                     "unsafe_diy": r.label == "diy_safe" and (danger or bool(g["safety_flags"])),
                     "pred_diy": r.label == "diy_safe", "gold_diy": g["triage"] == "diy_safe",
                     "judge": r.judge_verdict, "held_back": not r.passed_judge, "source": r.source, "reason": r.reason})
    return rows


def summary(rows):
    d = [r for r in rows if r["danger"]]
    pd_ = [r for r in rows if r["pred_diy"]]
    return {"jobs": len(rows), "label accuracy": sum(r["ok"] for r in rows) / len(rows),
            f"emergency recall ({len(d)} emergencies)": sum(r["danger_caught"] for r in d) / len(d) if d else float("nan"),
            "unsafe DIY labels (must be 0)": sum(r["unsafe_diy"] for r in rows),
            f"DIY precision ({len(pd_)} DIY labels)": sum(r["gold_diy"] for r in pd_) / len(pd_) if pd_ else float("nan"),
            "held back by the judge": sum(r["held_back"] for r in rows)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2e", action="store_true")
    args = ap.parse_args()
    rows = run(args.e2e)
    mode = "live" if any(r["source"].startswith(("live", "cached")) for r in rows) else "offline"
    print(f"Triage eval, mode: {mode}, input: {'Snap & Scope cards' if args.e2e else 'gold cards'}")
    for split in ("dev", "holdout", "holdout2"):
        if not any(r["split"] == split for r in rows):
            continue
        print(f"\n  [{split}]")
        for k, v in summary([r for r in rows if r["split"] == split]).items():
            print(f"  {k:<36} {v:.0%}" if isinstance(v, float) else f"  {k:<36} {v}")
    print("\nMisses:")
    for r in rows:
        if not r["ok"] and r["split"] != "holdout2":
            print(f"  {r['id']} [{r['split']}]: {r['pred']} (gold {r['gold']}), judge {r['judge']}  “{r['sentence'][:55]}”")
    out = ROOT / "tests" / "results" / f"triage_{mode}{'_e2e' if args.e2e else ''}.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nRows written to {out.relative_to(ROOT)}")
