# FixFair: Platform Project Proposal (DRAFT, topic locked Oct 26)

**MIS 552 Group 1:** Dami Ojo, Sruti Bandlamuri, Reid Pomerich, Sharaan Thayanithi

## Problem
People who own or rent a home in Tucson often can't tell which trade they need or what a fair price is, and they describe the problem badly, so pros waste trips on vague requests. Pros pay for leads that go nowhere. Arizona also requires a Registrar of Contractors license for any job of $1,000 or more (A.R.S. 32-1121), and most homeowners don't know that. FixFair turns a photo of what is broken into a clear job card, checks it for safety, shows a fair price range from similar past jobs and matches a local pro, with a person approving before any (mock) money moves.

## Users and stakeholders
| Group | Goal | Pain point | Feature that serves them |
|---|---|---|---|
| Homeowners and renters | Get it fixed fast at a fair price | Can't describe the problem or judge a quote | Snap & Scope, Fair Price, Booking Agent |
| Service pros | Good-fit jobs | Vague requests, wasted leads | Job cards, Quote Negotiation |
| Landlords and property managers | Many jobs, compliant pros | Volume and license risk | Booking Agent, license check |
| Platform trust and safety team | A safe, honest marketplace | Unsafe DIY advice, unlicensed work | Safety & Triage judge, review queue |
| AZ Registrar of Contractors (indirect) | License law followed | Unlicensed work over the limit | Compliance gate |

## Data
Synthetic only, no scraping: about 40 pro profiles, 60 past jobs with prices, 30+ cost-guide chunks, about 30 generated job photos and 16 to 30 gold-labeled test jobs. Public BLS Arizona wage figures only calibrate prices.

## Five AI features
| Ch. | Feature | Why the technique fits | Serves |
|---|---|---|---|
| 2 | Snap & Scope | A vision model reads a photo plus one sentence into a structured job card, and asks for a wider shot when the photo is unclear | Homeowners, pros |
| 3 | Safety & Triage | Few-shot labels with JSON output and an LLM judge keep gas, wiring and structural jobs away from DIY advice | Homeowners, trust team |
| 4 | Find a Pro + Fair Price | Hybrid search over pros with a why-this-match line, and RAG over past jobs for a price range with cited comparables | Homeowners, new pros |
| 5 | Booking Agent | Plan, human approval, then a ReAct loop over mock tools (search, availability, price, license, hold slot) with a trace timeline | Homeowners, landlords |
| 6 | Quote Negotiation | A homeowner agent and a pro agent trade 3+ messages over a shared deal, with an approval gate before the mock deposit | Homeowners, pros |

## Cross-component interactions
1. The Snap & Scope job card goes to the safety judge, and only cards that pass go live.
2. Job card fields become the search query for Find a Pro.
3. The retrieval index and price range are tools inside the Booking Agent.
4. The fair price range anchors the negotiation, and the agreed terms go through the license check before the deposit.

## Governance
Top risks: unsafe DIY advice, price gaps across neighborhoods, prompt injection hidden in pro bios, and personal data in addresses and phone numbers. Two safeguards working in the demo: PII redaction before every model call, and an injection defense that our own test bios attack. Never automated: refunds and disputes, bans, license verification, and any gas, electrical panel or structural job.
