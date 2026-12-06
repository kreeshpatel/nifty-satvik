# A v2. Confirm-or-exit, ex-date-and-ratio confirmation: method, fixed before any v2 result (2026-12-06)

**Post-first-look revision.** v1 failed its pass mark: 39 real crashes were held, and every one was confirmed by an
`An*.txt` announcement alone (`README.md`). The owner revised the rule on 2026-12-06. The reason: **An carries
announcement dates, not ex-dates**, so it cannot place a corporate action on the gap session. This revision was made
after seeing v1's results. It counts toward multiplicity, and v1 stays reported beside it.

**Goal line.** This is Build track item 2 (EOD risk scan / CA hold). Measurement and shadow only. No trial counter
moves; standing counts: screens 25 · sealed opens 4 · n_trials 3. No sealed read. A live switch needs the owner's
go-ahead naming it.

## Rule v2 (owner, 2026-12-06)

For each held gap (open or close ≥ 15% below the previous session's close):

- **CONFIRMED** only if BOTH of these hold:
  - **(i)** an **ex-date source** dates a corporate action within **±1 session** of the gap. Ex-date sources are a bc
    ex-date or record date, a vendor split/action date, or a row in our CA register.
  - **(ii)** that source's ratio implies a price factor f that matches the observed gap ratio g within tolerance:
    |g/f − 1| ≤ max(2%, ATR20%).

  When both hold, the CA engine restates the position and it is kept.
- **An announcements never confirm.** A share-count announcement for the name dated within the 90 sessions before the
  gap (through D) raises **AMBER "CA expected"** (reported column).
- **Unconfirmed and ratio-shaped or volume-consistent** (as in v1: within 2% of a standard factor, or 0.6k ≤ v ≤ 1.6k).
  The position exits at the next weekly close D, labelled "pending CA confirmation", with RED. A later confirmation
  restates the record.
- **Otherwise:** normal stops apply.
- **No hold survives past the next weekly close.**

## Definitions (fixed now)

- **D and point in time.** As in v1. A source counts for confirmation only if it was published by D. A matching
  source published after D is a later confirmation (restatement).
- **Observed gap ratio g.** The close ratio and the open ratio to the previous session's close are both tried. (ii)
  holds if either matches.
- **ATR20%.** The mean true range over the 20 sessions before the gap, from exchange high, low and close, divided by
  the previous session's close. With fewer than 10 sessions, the tolerance is 2%.
- **Price factor f per source:**
  - **bc:** `nq.data.ca_engine.parse_announcement(PURPOSE)["factor"]`. Bonus a:b gives b/(a+b); a face-value split
    gives new/old FV. A purpose with no parseable factor (demerger, rights, scheme) carries no ratio and **cannot
    confirm**.
  - **vendor** (yfinance `splits`): the entry x is the share multiplier, so f = 1/x.
  - **register:**
    - post-harvest rows use `implied_factor`, a price factor;
    - factor-correction rows use `factor`, skipping true_kind NONE;
    - demerger-register rows use 1/`implied_factor` when `implied_factor` ≠ 1 (the vendor's back-adjustment ratio).
      A row left as a cliff (implied_factor = 1) carries no ratio and cannot confirm [assumed].
- **Truth set: unchanged from v1** (METHOD.md), so v2 is scored on exactly the same events. Truth+ as in v1.

## Metrics

The v1 metrics, for v2 side by side with v1, www (#227), #274 original and #274 revised:
- confirmed and restated correctly;
- unnecessary exits, total and per year (÷ 7.48);
- crashes correctly exited;
- **real crashes held past one weekly close** (pass: **0**; also reported for the Nifty 500);
- restatements needed.

**Added for v2 (owner):** unnecessary exits per year also for **own-book names**, meaning symbols the live book or the
call record actually held or called. That set is the tickers in `results/issued_calls.json` plus the tickers in the
₹10L paper book's trade file. This is a name filter over the same 2019–2026 holds, not a date filter, because the
live record only starts in 2026.

## Pass and merge rule (owner)

v2 passes if it holds **0** real crashes past one weekly close. If it passes, #279 merges as SHADOW only. If it fails,
the result is reported and nothing merges.

## Anchor and re-derivation

- **Anchor:** the #274 rerun counts (3,410 / 1,837 / 4,573), as in v1, plus v1's own row reproduced: 39 crashes held.
- **Re-derivation:** a blind replica built from this note (and METHOD.md for the shared definitions) recomputes the v2
  row. A difference over 5% relative stops the report.

## Artifact checks to report

1. **Circular truth.** Truth contains the confirming sources, so (a) accuracy is flattered. Bounded by Truth+.
2. **Truth labels by physical check alone.** The ratio-and-volume truth events make up the unnecessary-exit row.
3. **The vendor list and the register are not point in time** (flatters (a)).
4. **Demergers carry no ratio** in bc, so they reach (a) only through the register.
5. **Worst-case population:** unadjusted prices.
