# Job feedback: three plans, one build

The professor suggested customer feedback for completed jobs at the Dec 7 presentation. Right now FixFair stops at
the booking and never learns whether it was right. We wrote three plans, reviewed each, and built the best parts
of all three. Code: `app/features/job_feedback.py`, page: `app/app_pages/feedback.py`, tests:
`tests/test_job_feedback.py`.

## Plan A: a plain review form

A "Job feedback" page with stars, "did it get fixed?", the final price and a comment, saved to a file.

| Strengths | Weaknesses |
|---|---|
| Small, low risk, easy to demo | The data goes nowhere: it doesn't close the loop |
| Familiar to homeowners | Anyone can review any pro, even one they never hired |
| | Stars alone repeat what every platform already has |

## Plan B: feedback that feeds the platform

Final prices become new comparables in the fair price range. Ratings update each pro's rating, which Find a Pro
uses. "How urgent was it really?" checks triage.

| Strengths | Weaknesses |
|---|---|
| Shows the point of feedback: better prices and triage | Ratings in the ranking break "ranked by fit, not by stars" |
| Real outcomes replace synthetic data over time | Rich-get-richer: established pros collect ratings and work |
| | Poisoning: one fake $5,000 "final price" shifts a range |
| | The live range and ranking would change under the demo (J01's $320 to $346) |

## Plan C: feedback as untrusted input

Only verified bookings may leave feedback. Every row goes through code checks and a review queue. A trust-team view
tracks it, in the same way as the rest of our Ch. 7 governance.

| Strengths | Weaknesses |
|---|---|
| Matches how we treat every other input (redact, screen, gate) | Heavy, and the homeowner sees little benefit |
| Stops fake reviews and poisoned prices | A queue with nothing downstream is just paperwork |
| Gives Sharaan's monitoring story real signals | |

## What we built: the best of each

| From | Feature |
|---|---|
| A | One page with four short answers (fixed? final price, stars, how urgent really) and an optional comment |
| C | **Verified bookings only**: an approved deposit for that job unlocks the form, once per job, and the homeowner can withdraw it |
| C | **Code checks, no model call** (so it works in cached mode): price far from the fair range, paid >25% over the agreed deal, a possible triage miss, a hazard word in the comment, not fixed, injection removed |
| C | Comments are **redacted and injection-screened** before storage and sanitized again on display |
| C | Flagged rows go to a **review queue**; clean rows count right away. In guest and login mode visitors see only their own rows and can't approve |
| B | **Next price range preview**: counted prices show what the range would become. The live range on Find a Pro never moves until a person adds them to the price data |
| B | **Smoothed rating**: the listed rating counts as 5 reviews, so one review can't make or break a pro. It is shown, not used: Find a Pro still ranks by fit |
| B | **Triage audit**: how many homeowners said "as urgent as FixFair said / less / more". "More" on a non-emergency is flagged |
| B + C | **Share of jobs to new pros** (5 years in business or fewer) against their share of the directory, to catch the rich-get-richer loop that ratings can start |

What we left out on purpose: ratings in the ranking (Plan B), and any automatic change to the live price range (Plan B).
Both would move the demo and invite poisoning. A person decides when customer prices join `data/past_jobs.json`.

## Where it shows in the app

- Negotiate: after you approve a mock deposit, a "Job done? Rate it" link appears.
- Job feedback (last page on the demo path, Ch. 7+): "Rate your job" and "What the trust team sees" tabs.
- Interaction 8: approved deposit > job feedback > code checks > review queue, price preview, smoothed rating, triage audit.

## Limits

- The feedback is stored in `state/feedback.json`, a mock over local files like homeowner memory.
- The thresholds (0.5x to 2x the range, 25% over agreed, 5-review prior, 5 years for "new") are team drafts, not tuned.
- With synthetic data there is no real feedback yet, so the monitors start empty.
