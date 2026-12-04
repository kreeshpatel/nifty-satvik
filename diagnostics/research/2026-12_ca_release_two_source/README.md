# F. Two-source corporate-action hold release: both rules fail the 0-wrong pass mark (owner item F, 2026-12-04)

**Goal line.** This is Build track item 2 (EOD risk scan / CA hold). It tests a replacement for the blind www listing
in the GENUINE_MOVE release (`nq/data/genuine_move.py`), so that a hold can never stand on a source Actions cannot
reach. **Research and shadow only.** Nothing live imports `nq/data/ca_release.py`, and the PR is not merged.

## The two rules (both stated before any result)

- **ORIGINAL (owner, pre-stated).** Release only if BOTH:
  1. the archived bc file shows no record date and no ex-date for the name (or a rename alias) within ±5 sessions of
     the gap, and no pending share-count entry; AND
  2. neither the open ratio nor the close ratio to the previous close is within 2% of a standard split/bonus factor
     (`ca_engine.standard_factors`).

  Anything else stays held. The decision is taken at gap+5, from files published by then.
- **REVISED (lead quant, 2026-12-04, from first principles).** A hold must never block a stop indefinitely.
  - Release when the bc file shows no record date or ex-date within ±5 sessions, confirmed on the 2 sessions after
    the gap. This is point in time: only files published by gap+2 count.
  - This applies **even if the gap is ratio-shaped**. Such a release is flagged RED.
  - A bc entry keeps the hold and routes the event to the CA engine.
  - Any hold still standing at the next weekly close gets a RED issue.
- **Pass mark (unchanged): 0 wrong releases.**
- **Definitions fixed before results** (`nq/data/ca_release.py` docstring):
  - "record/ex-date" covers any purpose;
  - "pending" means a share-count row already published whose dates fall after the window;
  - there is no standard demerger ratio, so a demerger is caught only by the bc file [assumed].

## Method

- **Script:** `pipelines/diagnostics/ca_release_two_source_2026_12.py`.
- **Window:** 2019-01-01..2026-06-24.
- **Candidates:**
  - the 5,544 sessions whose open or close fell ≥ 15% below the previous close on **unadjusted exchange prices**
    (bhavcopy EQ/BE/BZ). This is the #227 replay's set, worst case: a vendor that failed to adjust a real event;
  - plus 208 known events: the E2 standard bonuses and splits, and every demerger-register row. These are tested
    even when their gap is under 15%.
- **Live holds since the CA engine: 0.** No weekly scan has run since 2026-11-29, so there is no
  `results/ca_events.jsonl` on main [measured].
- **bc table:**
  - every daily PR zip from 2018-12-03 to 2026-12-04: 1,976 read and 114 missing (holidays), 664,678 rows. Script:
    `pipelines/diagnostics/bc_file_cache_2026_12.py`;
  - polite (≤ 2 requests/s); the cache is git-ignored and no raw file is committed;
  - parsed by `ca_release.parse_bc`, which keeps a comma inside PURPOSE (fault register row 30).
- **Truth.** A real share-count event for the name or an alias within ±3 sessions of the gap, from any of:
  - the 2026Q3 NSE corporate-actions harvest;
  - bc share-count rows;
  - the demerger register;
  - the E2 standard events.

  The BRIGADE, HAL and ONGC "bonuses" of 2020-03-23 are excluded: they were dividend days (#272).
- **Comparison.** The live www rule (#227), replayed as in `genuine_move_replay.py`, scored against the same truth.
- **Outputs:** `summary.json`; decisions per rule in `decisions_*.csv.gz` (derived rows only).

## Result [measured, `summary.json`]

The 5,544 historical holds:

| | ORIGINAL (pre-stated) | REVISED | live www rule (#227), same truth |
|---|---|---|---|
| released | 1,837 | 4,573 (2,731 ratio-shaped, RED) | 3,410 |
| correct releases | 1,831 | 4,555 | 3,356 |
| **wrong releases (a real CA freed)** | **6** (0 in the Nifty 500) | **18** (2 in the Nifty 500) | **54** (0 in the Nifty 500) |
| held, real CA | 723 | 711 | — |
| held, no CA (a stop blocked for nothing) | 2,984 | 260 | — |
| holds kept that www would have freed | 2,062 | 255 | — |
| max hold, released | 5 sessions | 2 sessions | — |
| max hold, held | **unbounded** (until owner review) | until restated; RED issue at the next weekly close | — |
| **pass (0 wrong)** | **FAIL** | **FAIL** | — |

**The 208 known events:**
- ORIGINAL holds all 208.
- REVISED wrongly releases 2: the 360ONE split of 2023-03-02 and the SHRIRAMFIN split of 2025-01-10.

**Why both fail [measured].** The exchange's bc file **does not list every share-count event**.
- SHRIRAMFIN's 5:1 split (ex 2025-01-10), 360ONE's split (2023-03-02) and 16 others have no bc row within 40 days. The
  check was made in the zips themselves (`Bc030125.csv`, `Bc080125.csv`, …).
- Most of the misses are SME or illiquid names. Two of the revised rule's misses are Nifty 500 stocks.
- The original rule's 6 misses all have gap ratios more than 2% away from a standard factor:
  - after-ex drift, as with ESSENTIA's 1:1 bonus closing at 0.522;
  - a factor outside the standard set, as with bonus 3:2 or 4:5.

**Reading.**
- The bc file cannot be the sole confirmation source.
- The original rule's ratio test catches what the bc file misses. Its price is 2,984 holds that block a stop with no
  corporate action behind them, because any 15–18% drop is within 2% of the 1:5 factor 0.833.
- The revised rule removes that block but inherits every bc-file gap.
- Neither may go live on this evidence. **UNDERPOWERED / KILL is the outcome; the rule is not retuned toward a pass.**

## Correction (loud)

#227's validation said the www release freed "0 of them" (no real corporate action) over 2019-01..2026-06-24. That
holds only on its own truth, the harvest listing on the event day. Against bc-file truth at ±3 sessions, the same
replay releases **54 real share-count events**, all outside the Nifty 500: chiefly ETF face-value splits, which the
harvest listing does not carry. Live exposure is none [inferred]: held positions are Nifty 500 members, and 0 of the
54 are. Recorded as fault register row 32.

## Artifact check

1. **Date parsing.** The exchange switched the bc dates to ISO in late 2025, and a day-first parse read 2025-12-05 as
   12 May. The first full run had this bug (ORIGINAL 11 wrong, REVISED 37). It is fixed and tested
   (`test_bc_dates_iso_and_dayfirst_both_parse_correctly`), and the run was repeated. The numbers above are the
   corrected run.
2. **Unadjusted prices as the hold trigger.** This is a worst case: live holds fire on vendor prices, which adjust
   most events. It inflates the count of real-CA holds, but not the wrong-release rate per real event.
3. **Truth window ±3 sessions.** This could tag an unrelated drop near a real event as wrong. The 18 + 6 wrong releases
   were each checked against a split/bonus ratio, and the gap ratios match the events (SHRIRAMFIN 0.189 for 5:1,
   360ONE 0.249).
4. **Truth includes bc rows.** That is circular for condition (1), but it can only add events, so it cannot hide a
   wrong release.

## Cheapest test that would change the answer

Add a third source for the release: the `An*.txt` announcements file in the same PR zip, or the CA harvest's
successor feed (#269 / Fly). Re-score the same 5,544 holds against the same pass mark. That would be a new
pre-stated rule, decided by the owner.
