# How we work (Group 1)

## Pick your part (nobody is assigned)
Every part is open. Pick the one you want:
1. Open the **Issues** tab and find the part you want (each issue is labeled with its chapter).
2. Comment "I'll take this" and assign yourself (Assignees > assign yourself).
3. One person per part to start. If two people want the same one, sort it out in the group chat or pair up on it.
4. The parts that nobody picks get shared out at the end, so speak up early.

| Part | Chapter | File(s) | Claimed by |
|---|---|---|---|
| Snap & Scope (photo to job card) | 2 | `app/features/snap_scope.py` | Reid |
| Synthetic data and photos | all | `data/`, `app/shared/data.py`, `scripts/` | Reid |
| Safety & Triage + judge | 3 | `app/features/safety_triage.py` | Reid |
| Find a Pro + Fair Price | 4 | `app/features/find_pro.py` | Sharaan (v1 by Reid) |
| Booking Agent | 5 | `app/features/booking_agent.py` | Reid |
| Quote Negotiation | 6 | `app/features/negotiation.py` | Reid |
| Governance layer | 7 | `app/shared/governance.py`, `app/shared/llm.py` | Reid |
| App shell and integration | all | `app/app.py` | open |
| Proposal and report assembly | all | `docs/` | open |

Update this table when you claim a part.

Work in your own file. Shared shapes live in `app/shared/schemas.py`; change them only after the group agrees.

## First time
```bash
git clone https://github.com/ojdare-cmyk/mis552-platform-project.git
cd mis552-platform-project
pip install -r requirements.txt
streamlit run app/app.py        # cached demo mode, no key
```

## Every time
```bash
git pull
git checkout -b yourname/feature     # e.g. reid/fair-price
# work, then
git add . && git commit -m "what you did"
git push -u origin yourname/feature  # open a Pull Request on GitHub, one teammate reviews
```

## Rules
- Never commit an API key. Live mode reads `OPENAI_API_KEY` from your environment.
- Synthetic data only. No scraping, no real people.
- Every system prompt goes in `prompts.md` with at least two versions.
- Every AI tool or prompt you use goes in `AI_USE_LOG.md` (the report's disclosure is built from it).
- Keep the repo private. It is graded group work.
