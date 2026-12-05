# What Prof. Zhang asked for, and where the UI meets it

Built Oct 30, 2026; statuses updated Dec 4 for the final code on `main`. Sources: the project brief (`MIS552_Platform_Project.pdf`, sections 4 and 5), the Oct 14 group meeting capture, the Sep 16 office hours, and the Chapter 5 lab (`05_agents_lab.ipynb`).

**Status key.** Met: works in cached mode today. Screen ready: the screen is final, but the logic behind it is a cached stand-in until the owner's GitHub issue lands.

| # | Requirement | Source | Where in the app | Status |
|---|---|---|---|---|
| 1 | Interactive web UI, not a notebook (a notebook loses the demo points) | Brief s.5 | Streamlit app, `app/app.py` | Met |
| 2 | 5+ tabs or pages, about one per feature | Brief s.3, s.5 | 7 pages in the top bar: Start here plus one page per chapter, 2 to 7 | Met |
| 3 | No cloud deployment needed; a web app is enough | Zhang, Oct 14 meeting | Runs locally with one command | Met |
| 4 | Real-time user-to-backend interaction, e.g. a query that retrieves and displays results | Zhang, Oct 14 meeting | Find a pro: type a search, matching pros return from `data/pros.json` on Enter. Also the Snap & scope sentence box and the Safety check filter parser | Met (hybrid BM25 + embeddings search, `app/features/find_pro.py`) |
| 5 | Synthetic data only, no scraping | Brief s.3, s.9; Sep 16 office hours (scraping must follow site terms) | All data from `data/*.json`; footer on every page says so | Met |
| 6 | JSON files, no database | README (attributed to Sep 16). **Not found word for word in the Sep 16 transcript on disk** [verify] | `app/shared/data.py` reads JSON only | Met |
| 7 | 3+ cross-component interactions, each observable in the UI | Brief Part C | Purple "Interaction 1 to 4" badges on Safety check, Find a pro, Booking agent and Negotiate; table and flowchart on Start here | Met (4 shown) |
| 8 | Outputs as cards, tables and badges; no raw JSON walls | Brief s.5 | Job card, pro cards, tables, badges everywhere. The only code block is the injection prompt preview, on purpose | Met |
| 9 | Retrieved evidence and citations visible | Brief s.5, Part B Ch. 4 | Fair price band chart plots every comparable; "Cited comparables" table with [H0xx] ids; citations repeated in the agent trace and the negotiation anchor | Met |
| 10 | Why-this-match explanation grounded in the data | Brief Part B Ch. 4 | "Why this match" line on every pro card | Met |
| 11 | Agent traces as timelines with tool names and arguments | Brief s.5, Part B Ch. 5 | Booking agent: step timeline, each step shows Thought, Action (`tool` plus arguments), Observation; reminders and refusals show as their own steps | Met (#11; recorded live runs replay for J01, J04 and J05) |
| 12 | Plan mode with human approval before acting | Brief Part B Ch. 5; Ch. 5 lab gate #1 | Booking agent: plan card, Approve / Reject / Reset. No tool runs before Approve | Met |
| 13 | ReAct loop over 3+ mock tools | Brief Part B Ch. 5 | 6 tools: search_pros, get_price_range, check_license, check_availability, hold_slot, remember_preference; hard 8-step cap | Met (#11, #16) |
| 14 | Hard step cap on every agent loop | Brief s.5, s.9 | Step cap slider on Booking agent (set it to 3 to watch the cap stop the loop); round cap on Negotiate | Met |
| 15 | Approval gates as explicit UI actions | Brief s.5 | "Approve plan" button; "Approve deposit" button, locked until the license gate passes | Met |
| 16 | State-changing tools are mocks; no real payments, messages or bookings | Brief s.5, s.9 | hold_slot and the deposit write to session state only. The deposit is not an agent tool (the Ch. 5 lab's "keep it out of the toolbox" rule) | Met |
| 17 | Ch. 6: 2+ agents, 3+ messages over shared state, two stakeholder sides | Brief Part B Ch. 6 | Negotiate: homeowner agent and pro agent (`app/features/negotiation.py`), each with its own system prompt and private limit, 4 to 12 messages, shared deal panel, offer chart, guardrail badges | Met (scripted fallback until a key is used) |
| 18 | Monitoring view | Brief Part B Ch. 6, Part D | Negotiate, Monitoring tab: agreement rate, gate blocks, deposits, median price by ZIP chart, run log | Met (session data) |
| 19 | Judge and safeguard verdicts as badges | Brief s.5 | Safety check verdict badges; license gate Passes / Blocked; injection and redaction badges | Met |
| 20 | Governance safeguards visible where they act | Brief s.5 | Redaction notice on Snap & scope; DIY refusal on Safety check; both gates on Negotiate; Trust & governance page | Met |
| 21 | Ch. 2 structured output with a fallback for hard inputs | Brief Part B Ch. 2 | Snap & scope: job card fields; a blurred or dark test photo (or "Blur the photo first") triggers the real photo quality gate and the ask-for-a-wider-shot card | Met (#10): live vision run recorded for the demo photo; keyword rules when there is no recording |
| 22 | Ch. 3 defined labels, few-shot, JSON, judge before the user sees it | Brief Part B Ch. 3 | Safety check: label and judge badges, rule layer, few-shot examples table, search-to-filters parser | Met (#11, judge v2 in #24; live: 92% dev, 90% holdout label accuracy on gold cards) |
| 23 | Risk register with 3+ risks, 2+ working safeguards, review boundary, monitoring plan, cost note | Brief Part D | Trust & governance: editable register (6 risks), PII redaction and injection screen live, "Never automated" list, monitoring metric with rollback condition, cost note | Met for the UI; cost numbers wait for live runs |
| 24 | Prompt-injection defense attacked by our own test case | Brief Part D | Injection defense tab: three attacks (P17, P26 and a homeowner attack), stripped sentences shown, delimited prompt preview; output sanitizer demo | Met (#11, #18): all three planted attacks caught; a paraphrase, a Spanish version and a polite note are not (see `docs/report_numbers.md`) |
| 25 | Cached demo mode: launches and demos every feature with no API key | Brief s.5 | Sidebar badge "Cached demo mode: no API key"; the whole app runs without a key | Met |
| 26 | Say which mode you are showing | Brief, presentation template | Sidebar badge switches to "Live mode" when `OPENAI_API_KEY` is set | Met |
| 27 | Live demo of 3+ features including a trace and an approval gate | Brief s.6 | Guided demo path on Start here; sidebar progress; "Next on the demo path" link on each page | Met |
| 28 | Failure evidence (2+ cases) | Brief s.3, Part B | Two candidates flagged in the UI: the J06 price range that mixed repairs with replacements (Find a pro; fixed in #3 by same-issue retrieval, kept as a before/after case), and addresses without a street suffix slipping past redaction (Trust & governance) | Candidates (the report picks two and diagnoses them). More found since: the bio review gate letting keyword lists through in small trades (Market integrity), the license gate trusting the agent's price (fixed in the Dec review), the judge holding J06 back on speculation, and J02's booking hitting the step cap |

**Still the team's own work, not the UI's:** the stakeholder analysis, the governance decisions (the register and the rollback threshold are drafts to edit), the four insight answers and every interpretation in the report.
