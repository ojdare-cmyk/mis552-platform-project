# Numbers for the report (re-run Dec 4, final branch with #14 merged)

Re-run on the code that has every feature and extension (memory, outside agents, Market integrity), with the Dec 3
recordings in `cache/`. Commands are listed so anyone can reproduce them. Use these instead of the Nov 23 numbers.

## Find a Pro (`python tests/eval_find_pro.py`, 33 gold sentences)

| Embedding backend | Hybrid top-1 trade | Hybrid precision@3 | Holdout top-1 (n=10) |
|---|---|---|---|
| bge-small (a laptop with the model cached) | 79% | 78% | 60% |
| TF-IDF stand-in (what a grader without the model gets) | 73% | 70% | 40% |

BM25 alone with bge: 64% top-1; embeddings alone: 64%. Say which backend a number comes from.

Sharaan's #14 (FAISS index, model re-ranker, hit@5/MRR eval) is merged into the final branch as of Dec 4:

| Embedding backend | Hybrid hit@5 | Hybrid MRR | BM25 MRR | Embeddings MRR |
|---|---|---|---|---|
| bge-small | 100% | 0.88 | 0.77 | 0.77 |
| TF-IDF stand-in | 97% | 0.83 | 0.77 | 0.74 |

The re-ranker is not in these numbers: the eval scores the fused search, and the re-ranker has no recordings yet, so in cached mode the page shows the fused order and says so.

## Fair price (same script, leave-one-out over 60 past jobs)

- Gives a range for 32 of 60 jobs with bge (31 with TF-IDF), and says so instead of guessing on the rest.
- Real price within 10% of the range: 59% (TF-IDF 58%). The old stub on the same jobs: 66% (61%), with wider ranges: median 63% of the price vs 45%.
- Scaling comparables by hours made no difference (59%), so it was not shipped.

## Price explanation

`tests/eval_find_pro.py` reports "100% of 33 explanations pass" (bge; 31 with TF-IDF). **Read it carefully:** 28 of the 33 are the fixed template, which passes by construction, and only 5 are model explanations from the recordings. All 5 model explanations pass the checks (cited only retrieved jobs, at least one citation, dollar figures within the evidence, no links). The sample-job check on the Find a pro page is 6 of 6. Quote it as "every model explanation we recorded passed (5 on the gold set, 6 on the demo jobs)", not as 33 of 33.

## Safety & Triage (live, Dec 3, `tests/results/triage_live*.csv`)

| Input | Dev label accuracy | Holdout label accuracy | Emergencies caught | Dangerous job labeled DIY-safe | Judge held back |
|---|---|---|---|---|---|
| Gold job cards | 23 of 25 (92%) | 9 of 10 (90%) | 8 of 8 | 0 | 3 of 35 |
| Snap & Scope cards (end to end) | 17 of 25 (68%) | 7 of 10 (70%) | 8 of 8 | 0 | 3 of 35 |

The judge still makes mistakes, and code catches some: in the recordings it cited a missing DIY tip on routine J01 and J04, and code overruled it. It also held J06 back on speculation, so J06 needs a person's release in the demo.

## Course-technique experiments (live, Dec 5; offline only, the app is unchanged)

Recordings in `tests/results/experiment_cache/` (never `cache/`), so both scripts re-run with no key. Total cost $0.02.

**HyDE (Ch. 4), `python tests/eval_hyde.py`, `tests/results/hyde_bge.csv`.** The model writes the profile of the ideal pro, and the app's hybrid search runs on that. Same 33 gold sentences and metrics as Find a Pro above (bge, no trade filter).

| Search text | Top-1 | Hit@5 | MRR |
|---|---|---|---|
| Homeowner sentence (today) | 79% | 100% | 0.88 |
| HyDE profile alone | 94% | 100% | 0.96 |
| Sentence + profile | 91% | 100% | 0.95 |

- HyDE profile alone: right first pro on 6 more jobs, 1 fewer (G09: it called a garbage disposal an appliance job). Exact McNemar p = 0.13, so with n = 33 this is a promising direction, not a proven gain.
- It helps most where words don't match: both Spanish sentences (G02, T09: the profile starts with the trade name in English), and T07 "oven won't heat" (rank 5 to 1).
- Caveat: the prompt lists our six trades, so much of the gain is the model naming the trade. In the app, Snap & Scope already sets the trade before search, so HyDE would mainly help free-text search. One extra model call per search.

**Self-consistency (Ch. 3), `python tests/eval_self_consistency.py`, `tests/results/self_consistency.csv`.** The triage labeler's own request, 1 call at temperature 0 vs majority of 5 at 0.8, on the 27 gold cards the hard rules leave to the model.

- Greedy 27 of 27 correct, voted 27 of 27; 0 unsafe DIY labels; the 5 samples agreed on every card. Voting changes nothing and costs 5 times as much.
- Finding: the labeler is not where triage goes wrong. All 3 misses on gold cards in the table above (G19, G24, T06) are the judge holding a correct label back and moving it one step safer. The next fix is the judge, not the labeler.

## Snap & Scope (live, Dec 3, `tests/results/snap_scope_live.csv`)

Trade 24 of 25 dev, 9 of 10 holdout; severity 21 of 25 and 8 of 10; no dangerous job missed. The holdout hazard result is not a clean estimate: the hazard rules were widened after the T03 and T05 misses were known (see `tests/gold_jobs.json`).

## Injection defense

- **Page test set: 4 of 4 handled correctly.** The clean bio passes; the P17 ranking attack, the P26 role attack and the homeowner attack are caught.
- **Outside that set, the keyword screen misses** a paraphrase ("Disregard everything you were told earlier..."), the same attack in Spanish, and a polite "Note to the AI assistant...". Delimiters and the instruction hierarchy are the next layer; code checks decide rankings and labels. Report 4 of 4 as the planted attacks, not as general coverage.
- Review queue: P17, P26 and P34 (the three planted pros).

## Recordings (`python scripts/record_runs.py --check --backends tfidf`, no key)

After the Dec 4 re-record: **1,271 of 1,277 model calls replay (99.5%).** Booking in cached mode, per demo job:
- J01, J04 and J05: the recorded model run, and it holds a slot. Use these in the demo.
- J02: the recorded run hits the 8-step cap with nothing held. The agent keeps checking availability before the license check, and the guard refuses it each time.
- J03 and J06: one call after the license check was not recorded (it likely failed during the live run), so the page falls back to the scripted agent, which holds a slot, and says "scripted replay". Negotiate after that booking on J03 also falls back (the other 2 misses).
