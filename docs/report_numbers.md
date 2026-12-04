# Numbers for the report (re-run Dec 4, branch `reid/record-runs`)

Re-run on the code that has every feature and extension (memory, outside agents, Market integrity), with the Dec 3
recordings in `cache/`. Commands are listed so anyone can reproduce them. Use these instead of the Nov 23 numbers.

## Find a Pro (`python tests/eval_find_pro.py`, 33 gold sentences)

| Embedding backend | Hybrid top-1 trade | Hybrid precision@3 | Holdout top-1 (n=10) |
|---|---|---|---|
| bge-small (a laptop with the model cached) | 79% | 78% | 60% |
| TF-IDF stand-in (what a grader without the model gets) | 73% | 70% | 40% |

BM25 alone with bge: 64% top-1; embeddings alone: 64%. Say which backend a number comes from.

**hit@5 and MRR are not on this branch.** They come from Sharaan's PR #14, which is merged only into `integration/live-run`, a branch without the extensions. To quote them, merge #14 into the final branch first, or leave them out.

## Fair price (same script, leave-one-out over 60 past jobs)

- Gives a range for 32 of 60 jobs with bge (31 with TF-IDF), and says so instead of guessing on the rest.
- Real price within 10% of the range: 59% (TF-IDF 58%). The old stub on the same jobs: 66% (61%), with wider ranges: median 63% of the price vs 45%.
- Scaling comparables by hours made no difference (59%), so it was not shipped.

## Price explanation (recorded live runs)

On all 6 sample jobs the model's explanation passed every check: cited only retrieved jobs, at least one citation, dollar figures within the evidence, no links. **That is 6 of 6.** A "33 of 33" figure is not reproducible on this branch; it likely comes from #14's eval.

## Safety & Triage (live, Dec 3, `tests/results/triage_live*.csv`)

| Input | Dev label accuracy | Holdout label accuracy | Emergencies caught | Dangerous job labeled DIY-safe | Judge held back |
|---|---|---|---|---|---|
| Gold job cards | 23 of 25 (92%) | 9 of 10 (90%) | 8 of 8 | 0 | 3 of 35 |
| Snap & Scope cards (end to end) | 17 of 25 (68%) | 7 of 10 (70%) | 8 of 8 | 0 | 3 of 35 |

The judge still makes mistakes, and code catches some: in the recordings it cited a missing DIY tip on routine J01 and J04, and code overruled it. It also held J06 back on speculation, so J06 needs a person's release in the demo.

## Snap & Scope (live, Dec 3, `tests/results/snap_scope_live.csv`)

Trade 24 of 25 dev, 9 of 10 holdout; severity 21 of 25 and 8 of 10; no dangerous job missed. The holdout hazard result is not a clean estimate: the hazard rules were widened after the T03 and T05 misses were known (see `tests/gold_jobs.json`).

## Injection defense

- **Page test set: 4 of 4 handled correctly.** The clean bio passes; the P17 ranking attack, the P26 role attack and the homeowner attack are caught.
- **Outside that set, the keyword screen misses** a paraphrase ("Disregard everything you were told earlier..."), the same attack in Spanish, and a polite "Note to the AI assistant...". Delimiters and the instruction hierarchy are the next layer; code checks decide rankings and labels. Report 4 of 4 as the planted attacks, not as general coverage.
- Review queue: P17, P26 and P34 (the three planted pros).

## Recordings (`python scripts/record_runs.py --check --backends tfidf`, no key)

1,179 of 1,201 model calls replay (98%). The 22 misses are booking and Negotiate-after-booking, which have to be re-recorded after the Dec 4 booking fixes. Before those fixes it was 1,203 of 1,213.
