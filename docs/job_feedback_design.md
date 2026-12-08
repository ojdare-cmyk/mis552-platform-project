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
| C | **Verified bookings only**: the deposit for that job, approved by this homeowner, unlocks the form. Once per job; the homeowner can withdraw it. Switching the sidebar homeowner doesn't borrow someone else's deposit |
| C | **Code checks, no model call** (so it works in cached mode): price outside 0.75x to 1.33x the fair range (or outside the range itself when it rests on fewer than 4 past jobs), paid >25% over the agreed deal, a possible triage miss, a hazard word in the comment, not fixed, injection removed, a review burst (a pro's 3rd review in one day) |
| C | Comments are **redacted and injection-screened** before storage and sanitized again on display |
| C | Flagged rows go to a **review queue**; clean rows count right away. In guest and login mode visitors see only their own rows and can't approve |
| B | **Next price range preview**: counted prices show what the range would become. The preview takes at most half as many customer prices as real comparables. The live range on Find a Pro never moves until a person adds them to the price data |
| B | **Smoothed rating**: the listed rating counts as 10 reviews, so one review can't make or break a pro. It is shown, not used: Find a Pro still ranks by fit |
| B | **Triage audit**: how many homeowners said "as urgent as FixFair said / less / more". "More" on a non-emergency is flagged |
| B + C | **Share of jobs to new pros** (5 years in business or fewer) against their share of the directory, to catch the rich-get-richer loop that ratings can start |

What we left out on purpose: ratings in the ranking (Plan B), and any automatic change to the live price range (Plan B).
Both would move the demo and invite poisoning. A person decides when customer prices join `data/past_jobs.json`.

## Fake-review drills (`tests/test_fake_reviews.py`)

We attacked the feature with fake reviews. The first run found two weak spots: three fake 1-star reviews dropped a
4.9 pro to 3.44, and on J01 (only 2 past jobs, so the range is min to max) one fake price stretched the preview from
$320 to $241. We raised the prior from 5 to 10 reviews, lowered the daily limit from 3 to 2, and added the thin-data
check. Results after the fixes:

| Attack | What got through |
|---|---|
| Review with another homeowner's deposit (sidebar switch) | Nothing: refused, form locked |
| 10 fake 5-star reviews for the lowest-rated pro, one day | 2 of 10 counted; rating 3.7 to 3.92 |
| 10 fake 1-star reviews for the top-rated pro, one day | 2 of 10 counted; rating 4.9 to 4.25 |
| The same 5-star ring spread over 10 days | **All 10 counted; rating 3.7 to 4.35** (known limit) |
| Prices outside the band ($1, $49,000, 0.5x, 2x) | Nothing: all wait for review |
| 10 lowball prices just inside the band, J01 (2 past jobs) | Nothing: all wait for review; preview stays $320 to $346 |
| 10 lowball prices just inside the band, J04 (5 past jobs) | **2 join the preview: $130 to $272 becomes $98 to $242** (known limit) |
| Comments with injected instructions (4 phrasings) | Cut and flagged. Comments never go to a model anyway |

Known limits: a patient ring that stays under the daily limit isn't caught by code, and fake prices just inside the
band can shift the preview. Both are bounded (smoothing, the half-the-comparables cap), neither touches the live
range or the ranking, and both show up on the trust-team tab for a person to judge.

## Where it shows in the app

- Negotiate: after you approve a mock deposit, a "Job done? Rate it" link appears.
- Job feedback (last page on the demo path, Ch. 7+): "Rate your job" and "What the trust team sees" tabs.
- Interaction 8: approved deposit > job feedback > code checks > review queue, price preview, smoothed rating, triage audit.

## Limits

- The feedback is stored in `state/feedback.json`, a mock over local files like homeowner memory.
- The thresholds (0.75x to 1.33x the range, outside the range when it has under 4 past jobs, 25% over agreed, 2 reviews per pro per day, half-the-comparables cap, 10-review prior, 5 years for "new") are team drafts, not tuned.
- With synthetic data there is no real feedback yet, so the monitors start empty.
