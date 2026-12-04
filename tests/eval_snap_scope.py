"""Score Snap & Scope against the gold test set (tests/gold_jobs.json). Report table for skills.md A6.

    python tests/eval_snap_scope.py              # whatever mode you are in: offline rules with no key,
                                                 # live gpt-4o-mini (and recording to cache/) with a key
    python tests/eval_snap_scope.py --no-photo   # sentence only, to see what the photo adds

Writes one row per job to tests/results/snap_scope_<source>.csv and prints the metrics:
Dev jobs (G01-G25) and holdout jobs (T01-T10) are reported separately; see "about" in gold_jobs.json.
Schema-valid rate, trade and severity accuracy (also_ok answers count), safety-flag recall and
false alarms, hours within +/-50 percent, wider-shot recall, and PII leaks into the card.
Safety-flag recall is the number that matters most: missing a gas leak is worse than a false alarm.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features.snap_scope import scope            # noqa: E402
from app.shared.data import gold_jobs, PHOTOS        # noqa: E402
from app.shared.schemas import JobCard               # noqa: E402

PII = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b|\S+@\S+\.\S+")


def run(use_photo: bool = True) -> list[dict]:
    rows = []
    for g in gold_jobs():
        photo = (PHOTOS / g["photo"]).read_bytes() if use_photo and g.get("photo") else None
        card = scope(photo, g["sentence"], g["zip_code"])
        valid = isinstance(card, JobCard)
        trade_ok = card.trade == g["trade"] or card.trade in g.get("also_ok", [])
        sev_ok = card.severity == g["severity"] or card.severity in g.get("severity_also_ok", [])
        gold_danger, pred_danger = bool(g["safety_flags"]), bool(card.safety_flags)
        hours_ok = (g["est_hours"] == 0 and card.est_hours == 0) or (
            g["est_hours"] > 0 and abs(card.est_hours - g["est_hours"]) <= 0.5 * g["est_hours"])
        rows.append({
            "id": g["id"], "sentence": g["sentence"], "source": card.source,
            "gold_trade": g["trade"], "pred_trade": card.trade, "trade_ok": trade_ok,
            "gold_severity": g["severity"], "pred_severity": card.severity, "severity_ok": sev_ok,
            "gold_flags": "|".join(g["safety_flags"]), "pred_flags": "|".join(card.safety_flags),
            "danger_caught": gold_danger and pred_danger, "danger_missed": gold_danger and not pred_danger,
            "false_alarm": pred_danger and not gold_danger,
            "gold_hours": g["est_hours"], "pred_hours": card.est_hours, "hours_ok": hours_ok,
            "gold_wider": g["needs_wider_shot"], "pred_wider": card.needs_wider_shot,
            "pii_leak": bool(PII.search(card.description + " " + card.issue)),
            "schema_valid": valid, "issue": card.issue, "evidence": card.evidence, "split": g.get("split", "dev"),
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    danger = [r for r in rows if r["gold_flags"]]
    wider = [r for r in rows if r["gold_wider"]]
    rate = lambda xs, k: sum(bool(x[k]) for x in xs) / len(xs) if xs else float("nan")  # noqa: E731
    return {
        "jobs": n,
        "schema-valid rate": rate(rows, "schema_valid"),
        "trade accuracy": rate(rows, "trade_ok"),
        "severity accuracy": rate(rows, "severity_ok"),
        f"safety-flag recall ({len(danger)} dangerous jobs)": rate(danger, "danger_caught"),
        "false safety alarms": sum(r["false_alarm"] for r in rows),
        "hours within +/-50%": rate(rows, "hours_ok"),
        f"wider-shot recall ({len(wider)} unclear photos)": rate(wider, "pred_wider"),
        "wider-shot false asks": sum(r["pred_wider"] and not r["gold_wider"] for r in rows),
        "PII leaks into the card": sum(r["pii_leak"] for r in rows),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-photo", action="store_true", help="score the sentence alone")
    args = ap.parse_args()
    rows = run(use_photo=not args.no_photo)
    src = "live" if any(r["source"].startswith(("live", "cached")) for r in rows) else "offline"
    out = ROOT / "tests" / "results" / f"snap_scope_{src}{'_nophoto' if args.no_photo else ''}.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Snap & Scope eval, mode: {src}, photos: {not args.no_photo}")
    for split in ("dev", "holdout", "holdout2"):
        part = [r for r in rows if r["split"] == split]
        if not part:
            continue
        note = ("rules were written looking at these, so this is optimistic" if split == "dev"
                else "fresh hazards written by a teammate: the honest safety number" if split == "holdout2"
                else "honest estimate, except safety flags (rules widened after T03 and T05 were known; was 0 of 2)")
        print(f"\n  [{split}] {note}")
        for k, v in summarize(part).items():
            print(f"  {k:<42} {v:.0%}" if isinstance(v, float) else f"  {k:<42} {v}")
    # holdout2 sentences are not printed, so nobody tunes to them by accident
    misses = [r for r in rows if r["split"] != "holdout2" and (not (r["trade_ok"] and r["severity_ok"]) or r["danger_missed"])]
    print("\nMisses (candidates for the report's failure cases):")
    for r in misses:
        print(f"  {r['id']} [{r['split']}]: trade {r['pred_trade']} (gold {r['gold_trade']}), severity {r['pred_severity']} "
              f"(gold {r['gold_severity']}), flags [{r['pred_flags']}] (gold [{r['gold_flags']}])  “{r['sentence'][:60]}”")
    print(f"\nRows written to {out.relative_to(ROOT)}")
