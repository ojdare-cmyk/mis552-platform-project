"""Quote Negotiation: homeowner agent <-> pro agent, 3+ messages over a shared Deal, license check, approval gate before mock deposit.
Owner: open, claim it on GitHub  |  Chapter 6
Status: stub. Replace the cached logic with the real model call; keep the signature."""
from app.shared.schemas import Deal

def negotiate(deal: Deal, price_anchor: float, rounds: int = 3) -> list[dict]:
    raise NotImplementedError("TODO: two agents, return the message list")
