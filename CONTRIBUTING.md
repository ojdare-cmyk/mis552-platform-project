# How we work (Group 1)

## Who owns what (split to confirm in class Oct 26)
| Person | Feature | Your file | Your issue |
|---|---|---|---|
| Sruti | Ch. 2 Snap & Scope + synthetic data | `app/features/snap_scope.py`, `data/` | see Issues tab |
| Dami | Ch. 3 Safety & Triage, Ch. 7 governance, app shell | `app/features/safety_triage.py`, `app/shared/governance.py`, `app/app.py` | |
| Reid | Ch. 4 Find a Pro + Fair Price | `app/features/find_pro.py` | |
| Sharaan | Ch. 5 Booking Agent, Ch. 6 Negotiation | `app/features/booking_agent.py`, `app/features/negotiation.py` | |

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
