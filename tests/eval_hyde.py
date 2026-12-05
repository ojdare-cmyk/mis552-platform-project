"""Experiment (Ch. 4 HyDE, hypothetical document embeddings): search with a made-up ideal pro profile.

    python tests/eval_hyde.py               # first run needs OPENAI_API_KEY; later runs replay. bge if cached
    FIXFAIR_EMBED=tfidf python tests/eval_hyde.py

A homeowner's sentence ("popping sounds when it heats up") rarely uses the words in a pro's profile ("water heater
sediment flush"). HyDE asks the model to write the profile of the pro who would be the ideal match, then searches
with that profile instead of, or alongside, the sentence. Three ways, all through the app's own hybrid search
(BM25 + embeddings, RRF), no trade filter, same gold sentences and metrics as tests/eval_find_pro.py:
- query: the homeowner sentence (what Find a Pro does today)
- hyde: the hypothetical profile alone
- query+hyde: both, joined
A hit is a pro in the gold trade. Reports top-1, hit@5 and MRR (first hit in the top 10).

Caveat: the prompt lists FixFair's six trades so the profile looks like our directory entries, so part of any gain
is the model naming the trade, which a classifier could also do. The app is not changed: this is an offline
experiment. Recordings go to tests/results/experiment_cache/, never cache/. Rows go to tests/results/hyde_<backend>.csv.
"""
import csv
import os
import sys
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.features import find_pro as fp                   # noqa: E402
from app.shared import budget, data, llm                   # noqa: E402
from app.shared.governance import HIERARCHY, redact, wrap_untrusted   # noqa: E402

EXP_CACHE = ROOT / "tests" / "results" / "experiment_cache"
MODES = ("query", "hyde", "query+hyde")

HYDE_PROMPT = """You help FixFair, a home repair marketplace in Tucson, search its directory of pros.
Write the directory profile of the pro who would be the ideal match for the homeowner's request, in this form:
"<trade> <Name>. <Two sentences on the specific repairs they do.> Completed jobs: <two or three job names>."
<trade> is one of: appliance, electrical, handyman, hvac, plumbing, roofing. Use plain repair words, no claims about
licenses, years or guarantees.
{hierarchy}"""


class _Hyde(BaseModel):
    profile: str


def hypothetical_profile(sentence: str) -> str:
    msgs = [{"role": "system", "content": HYDE_PROMPT.format(hierarchy=HIERARCHY)},
            {"role": "user", "content": wrap_untrusted("homeowner_text", redact(sentence))}]
    return llm.call("hyde_profile", msgs, schema=_Hyde).parsed["profile"]


def first_hit(text: str, trade: str, pros) -> int | None:
    hits = fp.hybrid_search(text, pros, k=10)
    return next((i for i, m in enumerate(hits, 1) if m.pro.trade == trade), None)


def run(pros) -> list[dict]:
    rows = []
    for g in data.gold_jobs():
        if g["trade"] == "unknown":
            continue
        hyde = hypothetical_profile(g["sentence"])
        texts = {"query": g["sentence"], "hyde": hyde, "query+hyde": f"{g['sentence']} {hyde}"}
        row = {"id": g["id"], "split": g.get("split", "dev"), "trade": g["trade"], "sentence": g["sentence"],
               "profile": hyde}
        for mode, text in texts.items():
            row[f"{mode}_first_hit"] = first_hit(text, g["trade"], pros)
        rows.append(row)
    return rows


def summary(rows: list[dict]) -> dict:
    out = {}
    for mode in MODES:
        ranks = [r[f"{mode}_first_hit"] for r in rows]
        out[mode] = {"top1": sum(x == 1 for x in ranks) / len(ranks),
                     "hit5": sum(bool(x and x <= 5) for x in ranks) / len(ranks),
                     "mrr": sum(1 / x for x in ranks if x) / len(ranks)}
    return out


def main() -> int:
    llm.CACHE_DIR = EXP_CACHE
    os.environ.setdefault("FIXFAIR_DAILY_USD", "2")
    os.environ.setdefault("FIXFAIR_CLIENT_USD", "1")
    budget.set_client("experiments")
    be = fp.embed_backend()
    try:
        rows = run(data.pros())
    except llm.NoModel as e:
        print(f"Needs OPENAI_API_KEY for the first run, or the recordings in tests/results/experiment_cache "
              f"({e.reason}). Nothing was scored.")
        return 2
    print(f"HyDE on Find a Pro ({llm.MODEL} writes the profile; embeddings: {be}; n={len(rows)} gold sentences)")
    for mode, m in summary(rows).items():
        print(f"  {mode:11s} top-1 {m['top1']:.0%}   hit@5 {m['hit5']:.0%}   MRR {m['mrr']:.2f}")
    changed = [r for r in rows if r["query_first_hit"] != r["query+hyde_first_hit"]]
    print("\nJobs where query+hyde moved the first right-trade pro:")
    for r in changed:
        print(f"  {r['id']} ({r['trade']}): rank {r['query_first_hit']} -> {r['query+hyde_first_hit']}  "
              f"“{r['sentence'][:50]}”")
    out = ROOT / "tests" / "results" / f"hyde_{be}.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    spent = sum(c["usd"] for c in llm.COST_LOG if c["source"] == "live")
    print(f"\nRows written to {out.relative_to(ROOT)}. Live spend this run: ${spent:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
