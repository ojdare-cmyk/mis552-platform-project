"""Find a Pro + Fair Price: hybrid search (BM25 + embeddings) with why-this-match, RAG price range with cited comparables.
Owner: open, claim it on GitHub  |  Chapter 4
Status: stub. Replace the cached logic with the real model call; keep the signature."""
from statistics import quantiles
from app.shared.schemas import JobCard, Pro, PastJob, PriceRange

def search_pros(card: JobCard, pros: list[Pro], k: int = 3) -> list[tuple[Pro, str]]:
    """Cached version: same trade, sorted by rating. Live: BM25 + embeddings."""
    hits = sorted([p for p in pros if p.trade == card.trade], key=lambda p: -p.rating)[:k]
    return [(p, f"Same trade ({p.trade}), rated {p.rating}, ZIP {p.zip_code}") for p in hits]

def price_range(card: JobCard, past: list[PastJob]) -> PriceRange | None:
    comps = [j for j in past if j.trade == card.trade]
    if len(comps) < 2:
        return None
    prices = sorted(j.final_price for j in comps)
    q = quantiles(prices, n=4) if len(prices) >= 4 else [prices[0], 0, prices[-1]]
    return PriceRange(low=q[0], high=q[-1], comparables=[j.job_id for j in comps])
