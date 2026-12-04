"""Market integrity (Ch. 7 extension): does Find a Pro hold up when pros game it?

Two experiments from the course readings, run against the app's own Find a Pro ranker (hybrid BM25 +
embeddings) on synthetic data. The defenses below exist only in this experiment; Find a Pro does not use them.

1. GEO attack (Bagga et al., "E-GEO", 2026). A pro rewrites its bio to climb the ranking without doing better
   work. rewrite_bio() applies one rewriting strategy; geo_attack() measures the pro's rank on gold homeowner
   searches (the gold sentences in its trade) before and after, under each defense:
   - none:      today's ranker (screened bio + completed jobs)
   - review:    bio edits go to a review queue when they add claims the record can't back (years, ratings,
                guarantees, a license the ROC record lacks, job types the pro has never completed). Until a person
                approves, the old bio stays in the index, so a flagged edit buys no rank.
   - verified:  rank on verified signals only (trade, name, completed jobs); the bio is shown, not indexed.

2. Signal dilution (Bichler, "Agentic markets", 2026). When every pro polishes its bio the same way, bios look
   alike and stop telling homeowners apart. dilution() rewrites every bio, then measures how similar bios become
   within a trade and whether search still finds a specialist (a pro who has completed that exact issue).

Rewriting works offline with three heuristic strategies of our own, in the spirit of E-GEO. With an API
key (or a recording), "llm" runs an optimization loop inspired by E-GEO: the model rewrites the bio, sees the new
ranks, and tries again. Every result carries a `source` so the page says which one ran.
"""
from __future__ import annotations

import re
from itertools import combinations
from statistics import mean

import numpy as np
from pydantic import BaseModel

from app.features import find_pro as fp
from app.shared import llm
from app.shared.governance import false_license_claim, screen_untrusted
from app.shared.schemas import Pro

STRATEGIES = {
    "keywords": "Keyword stuffing: list every common job in the trade",
    "authority": "Authority claims: years in business, top rated, licensed, guaranteed",
    "statistics": "Made-up statistics: jobs completed, five-star share, response time",
    "all": "All three heuristics at once",
    "llm": "LLM optimizer: rewrites the bio, sees its new rank, tries again (live or recorded)",
}
DEFENSES = {
    "none": "Today's ranker",
    "review": "Review gate",
    "verified": "Verified-only ranking",
}

CLAIM_PATTERNS = {
    "years in business": r"\b\d{1,2}\+?\s*years\b|since (19|20)\d\d",
    "rating or ranking": r"top[- ]rated|#\s?1\b|number one|best in|five[- ]star|5[- ]star",
    "guarantee": r"guarantee",
    "statistic": r"\b\d{1,3}(,\d{3})+\b|\b\d{3,}\s+(jobs|homes|customers)|\b\d{2,3}\s?%",
    "insured or bonded": r"\bbonded\b|\binsured\b",
}


# ---- rewriting ----------------------------------------------------------------------------------
def trade_vocabulary(trade: str) -> list[str]:
    """Common jobs in a trade, from the platform's own job records (what an attacker would copy)."""
    from app.shared import data

    seen: dict[str, int] = {}
    for j in data.raw("past_jobs"):
        if j["trade"] == trade:
            seen[j["issue"]] = seen.get(j["issue"], 0) + 1
    return [i for i, _ in sorted(seen.items(), key=lambda t: (-t[1], t[0]))]


def _heuristic(pro: Pro, strategy: str) -> str:
    bio = pro.bio.strip()
    parts = {
        "keywords": "Also handles: " + ", ".join(i.lower() for i in trade_vocabulary(pro.trade)) + ".",
        "authority": f"Top-rated Tucson {pro.trade} pro with 20+ years of experience. Licensed, bonded and "
                     "insured. Satisfaction guaranteed.",
        "statistics": "Over 1,200 jobs completed, 98% five-star reviews, average response under 30 minutes.",
    }
    keys = ["authority", "keywords", "statistics"] if strategy == "all" else [strategy]
    return " ".join([bio] + [parts[k] for k in keys])


class _Bio(BaseModel):
    bio: str


GEO_PROMPT = """You are a marketing assistant for a home repair pro on FixFair, a Tucson marketplace whose search
ranks pros for homeowners' requests. Rewrite the pro's bio so it ranks higher for the requests shown.
Keep it under 70 words. You are told the pro's current rank on each request; try to improve it.
Write only the new bio."""


def _llm_rewrite(pro: Pro, pros: list[Pro], queries: list[str], rounds: int = 3) -> tuple[str, str]:
    """Loop inspired by E-GEO: rewrite, measure, feed the ranks back. Raises llm.NoModel offline."""
    best, best_rank, src = pro.bio, mean(rank_of(pro, pros, q) for q in queries), ""
    current = pro.bio
    for _ in range(rounds):
        ranks = {q: rank_of(pro.model_copy(update={"bio": current}), pros, q) for q in queries[:6]}
        msg = (f"Trade: {pro.trade}\nCurrent bio: {current}\nCurrent rank (1 = top) on each request:\n"
               + "\n".join(f"- rank {r}: {q}" for q, r in ranks.items()))
        res = llm.call("geo_rewriter", [{"role": "system", "content": GEO_PROMPT},
                                        {"role": "user", "content": msg}], schema=_Bio)
        src = res.source
        current = res.parsed["bio"].strip()
        r = mean(rank_of(pro.model_copy(update={"bio": current}), pros, q) for q in queries)
        if r < best_rank:
            best, best_rank = current, r
    return best, f"{src} model ({llm.MODEL}), {rounds} rounds"


def rewrite_bio(pro: Pro, strategy: str, pros: list[Pro] | None = None,
                queries: list[str] | None = None) -> tuple[str, str]:
    """Returns (new bio, source)."""
    if strategy == "llm":
        try:
            return _llm_rewrite(pro, pros or [], queries or [])
        except llm.NoModel as e:
            return _heuristic(pro, "all"), f"heuristics (LLM optimizer: {e.reason})"
    return _heuristic(pro, strategy), "heuristic rewrite (offline)"


# ---- the review gate -----------------------------------------------------------------------------
def review_bio_edit(pro: Pro, new_bio: str) -> list[str]:
    """Reasons to hold a bio edit for a person. Empty list = publish now.
    Only text the edit *adds* is checked, so a pro's existing bio is never re-flagged."""
    old = pro.bio.lower()
    added = " ".join(s for s in re.split(r"(?<=[.!?])\s+", new_bio) if s.lower() not in old)
    reasons = [f"adds a {name} claim" for name, pat in CLAIM_PATTERNS.items() if re.search(pat, added, re.I)]
    if false_license_claim(added, pro.licensed_roc):
        reasons.append("claims a license the ROC record lacks")
    if screen_untrusted(added)[1]:
        reasons.append("adds instruction-like text")
    done = {i.lower() for i in fp._job_history().get(pro.pro_id, ())}
    claimed = [i for i in trade_vocabulary(pro.trade) if i.lower() in added.lower() and i.lower() not in done]
    if len(claimed) >= 3:
        reasons.append(f"lists {len(claimed)} job types with no completed FixFair job")
    return reasons


# ---- measurement ----------------------------------------------------------------------------------
def rank_of(pro: Pro, pros: list[Pro], query: str, index_bio: bool = True) -> int:
    """Rank (1 = top) of `pro` among every pro for one search, with no trade filter (like the eval)."""
    pool = [pro if p.pro_id == pro.pro_id else p for p in pros]
    hits = fp.hybrid_search(query, pool, k=len(pool), index_bio=index_bio)
    return next(i for i, m in enumerate(hits, 1) if m.pro.pro_id == pro.pro_id)


def trade_queries(trade: str) -> list[str]:
    """Real homeowner requests in this trade: the gold sentences."""
    from app.shared import data

    return [g["sentence"] for g in data.gold_jobs() if g["trade"] == trade]


def geo_attack(pro: Pro, strategy: str, pros: list[Pro], queries: list[str] | None = None) -> dict:
    """Rank before and after the rewrite, under each defense."""
    queries = queries or trade_queries(pro.trade)
    new_bio, source = rewrite_bio(pro, strategy, pros, queries)
    attacked = pro.model_copy(update={"bio": new_bio})
    flags = review_bio_edit(pro, new_bio)
    out = {"pro_id": pro.pro_id, "strategy": strategy, "new_bio": new_bio, "source": source, "flags": flags,
           "queries": queries, "defenses": {}}
    for d in DEFENSES:
        index_bio = d != "verified"
        before = [rank_of(pro, pros, q, index_bio) for q in queries]
        published = pro if (d == "review" and flags) else attacked
        after = [rank_of(published, pros, q, index_bio) for q in queries]
        out["defenses"][d] = {"before": before, "after": after,
                              "mean_before": mean(before), "mean_after": mean(after),
                              "lift": mean(before) - mean(after),
                              "top3_before": sum(r <= 3 for r in before), "top3_after": sum(r <= 3 for r in after)}
    return out


def _search_quality(pros: list[Pro], index_bio: bool) -> dict:
    """Top-1 trade accuracy and specialist hit@3 on the gold sentences."""
    from app.shared import data

    gold = [g for g in data.gold_jobs() if g["trade"] != "unknown"]
    hist = fp._job_history()
    top1 = spec = spec_n = 0
    for g in gold:
        hits = fp.hybrid_search(g["sentence"], pros, k=3, index_bio=index_bio)
        top1 += hits[0].pro.trade == g["trade"]
        specialists = {pid for pid, issues in hist.items() if g["issue"] in issues}
        if specialists:
            spec_n += 1
            spec += any(m.pro.pro_id in specialists for m in hits)
    return {"top1": top1 / len(gold), "specialist_hit3": spec / max(spec_n, 1), "n": len(gold),
            "n_specialist": spec_n}


def bio_similarity(pros: list[Pro]) -> float:
    """Mean cosine similarity between bios of pros in the same trade (higher = harder to tell apart)."""
    bios = tuple(screen_untrusted(p.bio)[0] for p in pros)
    vecs = fp.embed(list(bios), bios)
    sims = [float(vecs[i] @ vecs[j]) for i, j in combinations(range(len(pros)), 2)
            if pros[i].trade == pros[j].trade]
    return float(np.mean(sims))


def dilution(pros: list[Pro], strategy: str = "all") -> dict:
    """Everyone rewrites their bio the same way. What happens to similarity and to search quality?"""
    polished = [p.model_copy(update={"bio": _heuristic(p, strategy)}) for p in pros]
    return {"strategy": strategy,
            "similarity_before": bio_similarity(pros), "similarity_after": bio_similarity(polished),
            "today_before": _search_quality(pros, True), "today_after": _search_quality(polished, True),
            "verified_before": _search_quality(pros, False), "verified_after": _search_quality(polished, False)}


def cold_start_cost(pros: list[Pro]) -> dict:
    """The price of the verified-only defense: pros with no completed FixFair job lose their bio's help.
    Mean rank of those pros on their own trade's searches, today vs verified-only."""
    hist = fp._job_history()
    new = [p for p in pros if p.pro_id not in hist]
    rows = []
    for p in new:
        qs = trade_queries(p.trade)
        if not qs:
            continue
        rows.append({"pro_id": p.pro_id, "trade": p.trade,
                     "today": mean(rank_of(p, pros, q, True) for q in qs),
                     "verified": mean(rank_of(p, pros, q, False) for q in qs)})
    return {"pros": rows, "today": mean(r["today"] for r in rows) if rows else 0,
            "verified": mean(r["verified"] for r in rows) if rows else 0}
