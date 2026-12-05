# MIS 552 Platform Project (Group 1)

**Working idea: FixFair**, a Tucson home repair marketplace. *Locked Oct 26, 2026 (Sharaan and Reid voted A; Dami A).*

| | |
|---|---|
| Team | Dami Ojo, Sruti Bandlamuri, Reid Pomerich, Sharaan Thayanithi (D2L Group 1) |
| Course | MIS 552 AI for Digital Platforms, Fall 2026, Prof. Hong Zhang |
| Status | **Final code on `main` (Dec 4).** Five chapter features, the Ch. 7 governance layer and three extensions (Market integrity, shared homeowner memory, outside agents over MCP), plus an output sanitizer, login modes and a spend cap. The graded cached demo replays recorded gpt-4o-mini runs from `cache/` (1,271 of 1,277 model calls). Numbers for the report: `docs/report_numbers.md`. |
| Topic status | **Locked Oct 26.** FixFair (A) over TrialBridge (B): Sharaan, Reid and Dami for A. To confirm with Prof. Zhang at office hours Wed Oct 28. |
| Proposal | One page, required, ungraded. D2L group dropbox "Platform Project Proposal" closes **Sun Nov 8, 11:59 PM**. The brief says Nov 1. **Team target: post by Sun Nov 1.** |
| Final | Report PDF, code and slides due **Sun Dec 13, 11:59 PM**. Presentations Mon Dec 7 or Wed Dec 9. |

## 1. The problem

People who own or rent a home often can't tell which trade they need. They don't know what a fair price is, and they describe the problem badly, so pros waste trips on vague requests. Pros pay for leads that go nowhere. Landlords need lots of small jobs done quickly, and they need licensed pros when the law calls for one. In Arizona, a job of $1,000 or more (labor plus materials), or any job that needs a permit, requires a Registrar of Contractors license (A.R.S. 32-1121).

**One-line pitch:** snap a photo of what is broken. FixFair turns it into a job card, checks it for safety, shows a fair price range from similar past Tucson jobs and matches a local pro. Then two agents settle the quote, and a person approves before any (mock) money moves.

## 2. Users (stakeholders)

| Stakeholder | Goal | Pain point | Served by |
|---|---|---|---|
| Homeowners and renters | Get it fixed fast at a fair price | Can't describe the problem; can't judge quotes | Snap & Scope, Fair Price, Booking Agent |
| Service pros | Good-fit jobs, less unpaid scoping | Vague requests, wasted leads | Job cards, Negotiation |
| Landlords and property managers | Many jobs, compliant pros | Volume and license risk | Booking Agent, license check |
| Platform trust and safety team | A safe, honest marketplace | Unsafe DIY advice, fake reviews, unlicensed work | Safety judge, review queue |
| AZ Registrar of Contractors (indirect) | License law followed | Unlicensed work over the limit | Compliance gate |

*The stakeholder analysis is the team's own work under the course AI policy. This table is a starting draft for the team to argue with.*

## 3. Five AI features, one per chapter

| Ch. | Feature | What it does | Serves |
|---|---|---|---|
| 2 | Snap & Scope | Vision model turns a photo plus one sentence into a structured job card (trade, issue, severity, hours, parts, safety flags). If the photo is unclear, it asks for a wider shot. | Homeowners, pros |
| 3 | Safety & Triage | Few-shot labels (emergency, urgent, routine, DIY-safe) with JSON output, then an LLM judge. A gas smell or exposed wiring never gets DIY advice and goes to a licensed pro. Also parses search text into filters ("leaky sink, Saturday, under $250"). | Homeowners, trust team |
| 4 | Find a Pro + Fair Price | Hybrid search (BM25 + embeddings in a FAISS index) over 40 synthetic pros, a model re-ranker on the top five, and a "why this match" line. RAG over about 60 synthetic past jobs gives a price range with cited comparables. | Homeowners, new pros |
| 5 | Booking Agent | Shows its plan for human approval first, then runs a ReAct loop over mock tools: search_pros, check_availability, get_price_range, check_license, hold_slot. The trace renders as a timeline. Hard step cap. | Homeowners, landlords |
| 6 | Quote Negotiation | A homeowner agent and a pro agent trade 3+ messages over a shared deal (scope, price, time). Any deal of $1,000+ with an unlicensed pro gets blocked. An approval gate sits before the mock deposit, plus a monitoring view. | Homeowners, pros |

**Extension (extra credit): Market integrity.** Stress-tests FixFair with three of the course readings on agentic markets: pros rewriting bios to game Find a Pro (E-GEO), every bio sounding alike (signal dilution, Bichler 2026), and pricing agents learning to keep quotes high (algorithmic collusion, Bichler et al.). Each tries out a defense: a review gate on unbacked bio claims, ranking on completed jobs, and hiding rivals' quotes. These are experiments on synthetic data. The defenses are not live in Find a Pro, and the page states what each number can and cannot show. Page: Market integrity; code: `app/features/market_integrity.py`, `app/features/market_sim.py`.

**Cross-component interactions (the brief needs 3+):**
1. Snap & Scope job card > Safety judge > only cards that pass go live (badge on the card)
2. Job card fields > search query > Find a Pro results
3. Retrieval index and price range > tools inside the Booking Agent (visible in the trace)
4. Fair price range > opening anchor for the negotiation; agreed terms > license check before the deposit
5. Booking hold and approved deposit > homeowner memory > personalized Find a Pro ranking and the homeowner agent's budget
6. Booking agent proposes a memory (`remember_preference`) > the homeowner confirms it > used in the next session
7. Outside agent (MCP) > Find a Pro, Fair Price and license tools > hold request > the homeowner approves in FixFair > memory

**Outside agents (MCP).** FixFair runs as an MCP server (`scripts/fixfair_mcp.py`, `app/features/mcp_server.py`), so a homeowner's own assistant (Claude, ChatGPT) can scope a job, search pros, read the fair range, check the license rule and request a hold. The rules run at the boundary in code: no payment or negotiation tool, the license check before any hold request, licensed pros only on safety jobs, screened bios, budget and history withheld, a call cap, an audit log, and every hold approved by the homeowner on FixFair's own Outside agents page.

**Shared memory.** One homeowner memory (`app/shared/memory.py`, a mock over local files in `state/`) is read and written by Find a Pro, the booking agent and Negotiate. Only the homeowner's own clicks and verified events (a hold, an approved deposit) write directly; agent suggestions wait for the homeowner; pro bios and negotiation messages can never write (memory-poisoning defense). The homeowner can see, confirm, delete, pause or clear it from the sidebar. Demo homeowners are in `data/homeowners.json`: one returning, one new.

**Governance (Ch. 7):** risk register (unsafe DIY advice, price gaps by neighborhood, prompt injection hidden in pro bios, PII in addresses and phone numbers, faked portfolio photos). Two safeguards work in the demo: PII redaction before every API call, and a delimiter plus instruction-hierarchy injection defense that our own test bios attack. An output sanitizer also strips images, links, HTML and URLs from every piece of model or user text before it is stored or shown, so injected text can't leak data through an image URL or phish with a link. Never automated: refunds and disputes, bans, license verification, and any gas, electrical-panel or structural job.

## 4. Data sources (all synthetic, per the brief)

| Data | How we make it |
|---|---|
| 40 pro profiles, 60 past jobs with prices, 30+ cost-guide chunks | Written with an LLM from a spec, then checked by hand. Stored as JSON (no database, per Prof. Zhang Sep 16) |
| 16 to 30 test jobs with gold labels | Written and labeled by the team. Used to measure extraction accuracy and to find the 2+ failure cases the report needs |
| About 30 job photos | Generated locally with SD-Turbo (same tool as HW1), so no licensing question |
| Labor-rate realism | Public BLS Arizona wage figures, used only to calibrate synthetic prices. No record is copied |
| Licensing rule | A short rulebook we write ourselves that summarizes A.R.S. 32-1121, so the compliance check can cite it |

**Not allowed:** scraping Thumbtack, Angi, Yelp or any live site; real emails, payments or bookings. Every state-changing tool is a mock over local files.

## 5. Architecture sketch

```
            photo + sentence                    search text
                  |                                  |
          [Ch2 Snap & Scope] --job card-->  [Ch3 Safety judge + query parser]
                  |                                  |
                  v                                  v
        (passes judge only)  ------------>  [Ch4 Find a Pro + Fair Price]
                                             one embedding index, BM25 hybrid
                                                     |
                                    tools: search_pros, get_price_range
                                                     v
                                   [Ch5 Booking Agent]  plan -> approve -> ReAct (cap)
                                                     |
                                     price anchor + chosen pro
                                                     v
                         [Ch6 Homeowner agent <-> Pro agent]  shared deal state
                                                     |
                               license check ($1,000 rule) -> APPROVAL GATE -> mock deposit
  -------------------------------------------------------------------------------------------
  [Ch7 Governance layer] PII redaction before every call | injection defense | review queue
                         | monitoring (median quote by ZIP) | cost log
  [Model gateway] cached mode (no key, replays recorded runs) | live mode (OPENAI_API_KEY env var)
  [Streamlit app] 6 tabs: Snap & Scope | Safety Check | Find a Pro | Booking Agent | Negotiate | Trust & Governance
```

## 6. Milestones

These are shared checkpoints, also set up as GitHub milestones. Nobody is assigned to one and no feature has to come first: claim a part, then set the milestone you're aiming for on its issue.

| By | Checkpoint |
|---|---|
| Wed Oct 28 | Topic checked with Prof. Zhang at office hours (2 to 3 PM, McClelland 430T) |
| Thu Oct 29 | Everyone has picked a part and sent 2 or 3 lines on it (issue #1) |
| **Sun Nov 1** | **Proposal posted to the D2L group dropbox** (D2L closes Nov 8; Dami is away Nov 5 to 9) |
| Sun Nov 8 | First pieces running: data spec agreed, at least one feature in the app |
| Mon Nov 16 | v1 of every part, shown at the in-class feedback session |
| Sun Nov 22 | All cross-component interactions fire in the UI (HW3 due Nov 22) |
| Sun Nov 29 | Governance safeguards, two failure cases, cached runs recorded |
| Sun Dec 6 | Report draft, slides, full rehearsal |
| Dec 7 or 9 | Present (18 to 20 min + 5 Q&A; live demo of 3+ features incl. an agent trace and an approval gate) |
| Sun Dec 13 | Submit report PDF, code and slides (aim Fri Dec 11) |

## 7. Who does what

Nobody is assigned. Each person picks the part they want by claiming its issue on GitHub. The live list of parts and who has claimed them is in CONTRIBUTING.md.

## 8. Rules we build by (from the brief)

- 5+ features (one each from Ch. 2 to 6), 3+ LLM agents with their own system prompts, 3+ interactions visible in the UI
- Streamlit app with 5+ tabs. Output shows as cards, tables and badges, never raw JSON. Evidence and citations stay visible. Agent traces render as timelines. Approval gates are real buttons
- **Cached demo mode:** the app launches and demos every feature with no API key. Live mode reads `OPENAI_API_KEY` from the environment. Never commit a key
- Every agent loop has a hard step cap. Mock tools only
- `prompts.md` holds every system prompt and at least two documented iterations. `AI_USE_LOG.md` records the tools and prompts used (the report's AI-use disclosure is built from it)
- Reused homework code (HW1 judge, HW2 retrieval and citation check, the Oct prototype's PII and injection modules) is allowed, but it has to be disclosed

## 9. Folder layout

```
app/        Streamlit app: app.py (navigation + sidebar), app_pages/ (one page per feature, in demo order),
            ui/ (shared cards, charts, badges; cached stand-ins until each feature lands),
            features/ (one file per owner), shared/ (schemas, data, governance)
data/       synthetic JSON + images
cache/      recorded runs for cached demo mode
tests/      gold-labeled test jobs and evaluation scripts
docs/       planning notes, including docs/skills.md (extraction + UI methods)
prompts.md  every system prompt + iterations
AI_USE_LOG.md
```

## 10. Run

Tested with Python 3.14 and Streamlit 1.67 on macOS. Streamlit 1.58 does not work (the pages use `st.title(icon=...)`).

```bash
pip install -r requirements.txt
streamlit run app/app.py          # cached demo mode: no key needed; replays the recorded runs in cache/
export OPENAI_API_KEY=...          # live mode only
python -m pytest tests/ -q             # headless check: every page, both gates, the step cap, Snap & Scope, data
python tests/eval_snap_scope.py        # Snap & Scope accuracy on the gold set (dev and holdout splits)
python tests/eval_triage.py            # triage accuracy, emergency recall, unsafe DIY labels
python scripts/run_market_integrity.py # Market integrity page: GEO attacks, dilution, pricing sim (about 3 minutes)
python scripts/fixfair_mcp.py          # FixFair MCP server over stdio (connect commands on the Outside agents page)
python scripts/record_runs.py          # with OPENAI_API_KEY set: record live runs into cache/ for the graded demo
python scripts/record_runs.py --check  # with no key: how much of the demo replays from cache/
```

**Deploying it publicly.** Never put demo mode on a public URL: its sidebar lets anyone switch homeowners. Pick one:

```bash
FIXFAIR_AUTH=guest streamlit run app/app.py   # each visitor gets a private sandbox (seeded demo memory, deleted after a day)
FIXFAIR_AUTH=login streamlit run app/app.py   # real sign-in with st.login; copy .streamlit/secrets.example.toml first
```

In both, the homeowner id comes from the session or the identity token (a salted hash, no email in file names), ids are checked before they touch a path, a homeowner can only decide on their own hold requests, and shared files are written atomically under a lock.

**Spend cap.** Every live call, the photo call included, is checked against a dollar cap first (`app/shared/budget.py`): `FIXFAIR_DAILY_USD` (default 1.00) and `FIXFAIR_CLIENT_USD` (default 0.10). Past it, the app uses recorded and offline results and says so. Raise both before recording a long batch of runs. Also set a spend limit on the OpenAI project: the ledger is a local file, so a host that wipes its disk resets it.

**Cached demo mode.** With no key, every model call is looked up in `cache/`, a recording of a live gpt-4o-mini run, and replayed. A call with no recording falls back to rules or a scripted run, and each page's source line says which one you are seeing. A recording replays only for a byte-identical request, so after any prompt change run `python scripts/record_runs.py` again with a key, then `--check`. Without the bge model cached, search uses a TF-IDF stand-in, which is what the recordings were made with.

The app has nine pages: Start here, one per chapter from 2 to 7, then the extensions Market integrity and Outside agents. Feature logic lives in `app/features/`, shared pieces in `app/shared/` (schemas, data, governance, memory, model gateway, spend cap, auth), and pages in `app/app_pages/`. What Prof. Zhang asked for and where the app meets it: `docs/ui_requirements_checklist.md`. Design sources: `docs/inspiration.md`.
