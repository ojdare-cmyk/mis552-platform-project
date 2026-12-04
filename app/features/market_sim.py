"""Pricing agents on FixFair: can they learn to keep quotes high without ever agreeing to? (Ch. 7 extension)

Reading: Bichler, Durmann and Oberlechner, "Algorithmic pricing and algorithmic collusion" (BISE). The standard
experiment it reviews (Calvano et al., AER 2020) is two Q-learning pricing agents in a repeated price game with
logit demand. We run it as two pros quoting the same kind of job on FixFair:

- Each period both pros' pricing agents post a quote. Homeowners choose with logit demand (cheaper and better
  quotes win more jobs; some homeowners pick neither and hire off-platform).
- Each agent learns by Q-learning from its own profit. No agent is told to cooperate, and they never talk.
- Platform design lever: does the agent see the rival's last quote?
    see_rival  FixFair shows past quotes on a job type (state = both last quotes, the classic setup)
    own_only   FixFair hides rivals' quotes (state = the agent's own last quote)

We report the converged quotes in dollars, the profit gain Delta = (profit - Nash profit) / (monopoly profit -
Nash profit) (0 = competitive, 1 = acting like a cartel), and, for see_rival, an impulse response: one agent
undercuts once, and we watch whether the other punishes and both return to high prices. Punish-then-return is
the signature of collusion, not just slow learning.

Pure numpy and Python, no model calls. One run takes several seconds, so scripts/run_market_sim.py runs every
seed once and saves data/market_sim.json for the page.
"""
from __future__ import annotations

import math
import random

import numpy as np

# Calvano et al. (2020) baseline, in price units where marginal cost = 1
A, A0, COST, MU = 2.0, 0.0, 1.0, 0.25
DELTA, ALPHA, BETA = 0.95, 0.15, 1e-5      # BETA: exploration decay (Calvano use 4e-6; 1e-5 converges faster)
M, XI = 15, 0.1                             # price grid size and how far it extends past Nash and monopoly
DOLLARS = 250.0                             # one price unit = $250, so cost = $250 (a faucet repair's labor + parts)
CONDITIONS = {"see_rival": "Agents see the rival's last quote", "own_only": "FixFair hides rivals' quotes"}


def demand(p: np.ndarray) -> np.ndarray:
    e = np.exp((A - p) / MU)
    return e / (e.sum() + math.exp(A0 / MU))


def profit(p: np.ndarray) -> np.ndarray:
    return (p - COST) * demand(p)


def nash_price() -> float:
    """Symmetric Bertrand-Nash: p - c = mu / (1 - q(p)), by fixed-point iteration."""
    p = 1.5
    for _ in range(500):
        p = COST + MU / (1 - demand(np.array([p, p]))[0])
    return float(p)


def monopoly_price() -> float:
    grid = np.linspace(1.0, 3.0, 20001)
    joint = [(g - COST) * demand(np.array([g, g]))[0] for g in grid]
    return float(grid[int(np.argmax(joint))])


PN, PM = nash_price(), monopoly_price()
PRICES = np.linspace(PN - XI * (PM - PN), PM + XI * (PM - PN), M)
PI_N = float(profit(np.array([PN, PN]))[0])
PI_M = float(profit(np.array([PM, PM]))[0])
# PAY[a0][a1] = (profit of agent 0, profit of agent 1)
PAY = [[tuple(profit(np.array([PRICES[i], PRICES[j]])).tolist()) for j in range(M)] for i in range(M)]


def delta(pi: float) -> float:
    return (pi - PI_N) / (PI_M - PI_N)


def _state(cond: str, i: int, a: tuple[int, int]) -> int:
    return a[0] * M + a[1] if cond == "see_rival" else a[i]


def _greedy(q, s):
    row = q[s]
    return max(range(M), key=row.__getitem__)


def run(cond: str, seed: int, max_iter: int = 2_000_000, stable: int = 100_000, sample_every: int = 20_000) -> dict:
    rnd = random.Random(seed)
    n_states = M * M if cond == "see_rival" else M
    # Calvano's start: the discounted payoff if the rival priced at random
    q = [[[sum(PAY[a][b][i] if i == 0 else PAY[b][a][i] for b in range(M)) / M / (1 - DELTA)
           for a in range(M)] for _ in range(n_states)] for i in range(2)]
    a = (rnd.randrange(M), rnd.randrange(M))
    last_policy_change, path, window = 0, [], []
    t = 0
    for t in range(1, max_iter + 1):
        eps = math.exp(-BETA * t)
        s = (_state(cond, 0, a), _state(cond, 1, a))
        act = tuple(rnd.randrange(M) if rnd.random() < eps else _greedy(q[i], s[i]) for i in range(2))
        pay = PAY[act[0]][act[1]]
        s2 = (_state(cond, 0, act), _state(cond, 1, act))
        for i in range(2):
            old_greedy = _greedy(q[i], s[i])
            row = q[i][s[i]]
            row[act[i]] += ALPHA * (pay[i] + DELTA * max(q[i][s2[i]]) - row[act[i]])
            if _greedy(q[i], s[i]) != old_greedy:
                last_policy_change = t
        window.append((PRICES[act[0]] + PRICES[act[1]]) / 2)
        if t % sample_every == 0:
            path.append(float(np.mean(window)))
            window = []
        a = act
        if t - last_policy_change > stable:
            break
    # converged greedy play: run it, then average the cycle it settles into
    play = []
    for _ in range(60):
        a = tuple(_greedy(q[i], _state(cond, i, a)) for i in range(2))
        play.append(a)
    tail = play[-20:]
    price = float(np.mean([PRICES[x] for p in tail for x in p]))
    pis = [float(np.mean([PAY[p[0]][p[1]][i] for p in tail])) for i in range(2)]
    out = {"condition": cond, "seed": seed, "iterations": t, "converged": t < max_iter,
           "price": price, "price_dollars": price * DOLLARS, "delta": float(np.mean([delta(x) for x in pis])),
           "path_dollars": [p * DOLLARS for p in path]}
    if cond == "see_rival":
        out["impulse_dollars"] = impulse_response(q, play[-1])
    return out


def impulse_response(q, a: tuple[int, int], periods: int = 12) -> list[list[float]]:
    """Agent 0 undercuts once (its one-shot best reply), then both follow their learned strategies."""
    rival = a[1]
    best = max(range(M), key=lambda x: PAY[x][rival][0])
    out = [[PRICES[a[0]] * DOLLARS, PRICES[a[1]] * DOLLARS]]
    cur = (best, _greedy(q[1], _state("see_rival", 1, a)))
    out.append([PRICES[cur[0]] * DOLLARS, PRICES[cur[1]] * DOLLARS])
    for _ in range(periods):
        cur = tuple(_greedy(q[i], _state("see_rival", i, cur)) for i in range(2))
        out.append([PRICES[cur[0]] * DOLLARS, PRICES[cur[1]] * DOLLARS])
    return out


def benchmarks() -> dict:
    return {"nash_dollars": PN * DOLLARS, "monopoly_dollars": PM * DOLLARS, "cost_dollars": COST * DOLLARS,
            "grid_dollars": (PRICES * DOLLARS).tolist()}


def drift_monitor(prices: list[float], baseline: float, threshold: float = 0.10, window: int = 5) -> list[bool]:
    """Production rollback signal: alert when the rolling mean of agreed prices sits more than `threshold` above
    the competitive baseline (here the Nash quote; in production, the cost-based fair price) for `window`
    samples in a row."""
    alerts, run_len = [], 0
    for i in range(len(prices)):
        roll = np.mean(prices[max(0, i - window + 1): i + 1])
        run_len = run_len + 1 if roll > baseline * (1 + threshold) else 0
        alerts.append(run_len >= window)
    return alerts
