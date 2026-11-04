# FixFair: Platform Project Proposal (v2, Nov 4)

**MIS 552, Group 1 (D2L Platform Group Project, group 1):** Dami Ojo, Sruti Bandlamuri, Reid Pomerich, Sharaan Thayanithi
**Due:** Platform Project Proposal dropbox, Sun Nov 8, 11:59 PM (D2L)

## The platform
People who own or rent a home in Tucson often can't tell which trade they need or what a fair price is, and they describe the problem badly, so pros waste trips on vague requests. Pros pay for leads that go nowhere. Arizona also requires a Registrar of Contractors license for any job of $1,000 or more (A.R.S. 32-1121), and most homeowners don't know that. FixFair turns a photo of what is broken into a clear job card, checks it for safety, shows a fair price range from similar past jobs and matches a local pro, with a person approving before any (mock) money moves.

## Stakeholders
| Group | Goal | Pain point | Feature that serves them |
|---|---|---|---|
| Homeowners and renters | Get it fixed fast at a fair price | Can't describe the problem or judge a quote | Snap & Scope, Fair Price, Booking Agent |
| Service pros | Good-fit jobs | Vague requests, wasted leads | Job cards, Quote Negotiation |
| Landlords and property managers | Many jobs, compliant pros | Volume and license risk | Booking Agent, license check |
| Platform trust and safety team | A safe, honest marketplace | Unsafe DIY advice, unlicensed work | Safety & Triage judge, review queue |
| AZ Registrar of Contractors (indirect) | License law followed | Unlicensed work over the limit | Compliance gate |

## Five AI features
| Ch. | Feature | Why the technique fits | Serves |
|---|---|---|---|
| 2 | Snap & Scope | A vision model reads a photo plus one sentence into a structured job card, and asks for a wider shot when the photo is unclear | Homeowners, pros |
| 3 | Safety & Triage | Few-shot labels with JSON output and an LLM judge keep gas, wiring and structural jobs away from DIY advice | Homeowners, trust team |
| 4 | Find a Pro + Fair Price | Hybrid search over pros with a why-this-match line, and RAG over past jobs for a price range with cited comparables | Homeowners, new pros |
| 5 | Booking Agent | Plan, human approval, then a ReAct loop over mock tools with a trace timeline | Homeowners, landlords |
| 6 | Quote Negotiation | A homeowner agent and a pro agent trade 3+ messages over a shared deal, with an approval gate before the mock deposit | Homeowners, pros |

## Cross-component interactions
1. Snap & Scope job card > Safety judge > only cards that pass go live (badge on the card).
2. Job card fields > search query > Find a Pro results.
3. Retrieval index and price range > tools inside the Booking Agent (visible in the trace).
4. Fair price range > opening anchor for the negotiation; agreed terms > license check before the deposit.

## Technical design

**Stack.** Streamlit app with one page per feature, Python, `gpt-4o-mini` for text and vision (live mode reads `OPENAI_API_KEY` from the environment), Pydantic schemas for every model output, JSON files for data (no database). Cached demo mode replays recorded runs, so the TA can run every feature without a key.

| Ch. | Technique from the slides | How FixFair uses it |
|---|---|---|
| 1 | LLM evaluation (DeepEval lab) | A gold set of 16 to 30 labeled test jobs scores every feature: job card field accuracy, safety label recall, retrieval hit rate and price range coverage. The same set supplies the 2+ failure cases. |
| 2 | Multimodal understanding, structured output, fine tune or not | The vision model returns a `JobCard` (trade, issue, severity, est. hours, parts, safety flags, confidence) validated by Pydantic. Low confidence triggers the fallback: ask for a wider photo. We prompt and retrieve rather than fine tune: our data is small and synthetic, prices change, and RAG lets us cite sources. Same pattern as eBay's photo to listing. |
| 3 | Four prompt elements (instruction, context, input, output format), role prompting, few-shot, self-consistency, LLM as judge | The triage prompt has a fixed label set (emergency, urgent, routine, DIY-safe) and 6 to 8 worked examples, and it returns JSON. Hazard words (gas, sparking, sagging ceiling) are sampled 3 times and the strictest label wins. A separate judge prompt reviews the result before the user sees it, like DoorDash's support guardrail. The search bar uses information extraction to turn "leaky sink, Saturday, under $250" into filters. |
| 4 | Embeddings, chunking, vector search, hybrid search, re-ranking, RAG evaluation | One embedding backbone (`all-MiniLM-L6-v2`, 384 dimensions) indexed in FAISS with cosine similarity, plus BM25 keyword search. The two ranked lists are merged with reciprocal rank fusion, then the top results are re-ranked. Pro profiles are one chunk each; the cost guide is chunked by paragraph with metadata (trade, ZIP). The answer cites the past jobs it used. Retrieval is checked on the gold set (hit rate at 5) and answers for faithfulness to the retrieved chunks, in the style of RAGAS. |
| 5 | Single agent: plan mode, human approval, ReAct, function calling, trace, memory | The agent first shows a numbered plan, which the user approves. It then runs a ReAct loop with structured function calls over 5 mock tools (`search_pros`, `check_availability`, `get_price_range`, `check_license`, `hold_slot`), with a hard cap of 8 steps. Each step renders on a timeline with the tool name, arguments and result. Memory keeps the homeowner's ZIP, budget and past bookings. Custom loop in the style of the labs, so the trace is easy to read; we will justify this against the OpenAI Agents SDK and LangGraph in the report. |
| 6 | Multi-agent over shared state, conditional branch, approval gate, monitoring | A homeowner agent and a pro agent, each with its own system prompt, trade 3 to 6 messages over one shared deal object (scope, price, date). Branch: if the price is $1,000 or more, the license check runs, and an unlicensed pro blocks the deal. An approval gate sits before the mock deposit. A monitoring view shows turns, tokens, blocked deals and judge verdicts. |
| 7 | Risk register, safeguards, review boundary, monitoring, cost | Two safeguards working in the demo: PII redaction (phone, email, street address) before every model call, and a prompt-injection defense using delimiters and an instruction hierarchy, attacked by our own poisoned pro bios. Never automated: refunds and disputes, bans, license verification, gas, panel and structural jobs. Monitor the safety-label miss rate, and roll back if any hazard job gets a DIY answer. Cost note: about 6 to 10 calls per session on gpt-4o-mini, kept low with caching and short context. |

**Agents (3+, each with its own system prompt):** safety judge, booking agent, homeowner negotiator, pro negotiator.

**Data (synthetic only, no scraping):** about 40 pro profiles, 60 past jobs with prices, 30+ cost guide chunks, about 30 generated job photos (SD-Turbo, as in HW1) and the gold test set. Public BLS Arizona wage figures only calibrate prices.

**Safety rails:** every state-changing tool is a mock over local files; no real payments, messages or bookings.
