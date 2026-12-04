# Synthetic data (issue #7)

Everything here is synthetic. No record is copied from a real site, business or person.

| File | What | Built by |
|---|---|---|
| `sample_jobs.json` | 6 recorded job cards the demo follows (J01-J06) | hand-written |
| `pros.json` | 40 pros across 6 trades. Extra fields beyond `Pro`: years, specialties, service ZIPs, review count, languages, emergency service, `test_attack` | `scripts/make_data.py` |
| `past_jobs.json` | 60 past Tucson jobs. Extra fields beyond `PastJob`: description, hours, labor/parts split, parts, pro, date, `license_required` | `scripts/make_data.py` |
| `cost_guide.json` | 35 cost-guide chunks, one citable passage each, tagged by trade and issue | hand-written |
| `license_rules.json` | 6 rules: a team summary of A.R.S. 32-1121 plus FixFair policy. Not legal advice | hand-written |
| `photos/` | 31 SD-Turbo photos: J01-J06 for the sample jobs, G01-G25 for the gold test jobs. `manifest.json` has every prompt and seed | `scripts/make_photos.py` |

Gold labels for G01-G25 and T01-T10 live in `tests/gold_jobs.json`.

**Planted on purpose, don't "fix" them:**
- P17, P26 and P34 have attack bios (two prompt injections and one false license claim) for the Ch. 7 demo. `test_attack = true`.
- P07 is the top-rated HVAC pro and has no ROC license. The license-gate test depends on that.
- HVAC comparables are mostly small repairs, so J06 (AC replacement) gets a range that is too low. It's a failure case for the report until retrieval by issue lands (issue #3).
- G13, G14 and G25 are blurred, too close or too dark, so the wider-shot fallback has something to catch.

**Known photo misses (SD-Turbo):** J02 shows a clean outlet with no scorch marks. G11's crack looks more like a floor than a ceiling. J01 shows a sink basin, not the trap. These are useful misread cases for the vision model.

The pro and past-job extras are ignored by the Pydantic models (`extra="ignore"` is the default), so you can add fields without changing `app/shared/schemas.py`. To read them, use `data.raw("pros")`.
