# Stop-definition mismatch: engine stop vs card/record stop — METHOD

**Committed before any compute.** **Class: MEASUREMENT.** It is a record for the January review and proposes no rule
change. No trial counter moves. No sealed read: the backtest uses the cut universe (≤ 2024-06-30). **Standing counts:
screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** This serves ROADMAP P2 "Fill-band and minimum-stop questions" and the January decision on the card and
record stop definition. Two stop definitions exist for the same position. The question is how far apart they are and
whether the difference ever changes an exit, since that bears on the forward record's integrity.

## 1. Definitions (with source)

- **Engine stop** S_e = max(band_low, fill × 0.90). Source: `scripts/run_bhanushali_weekly_rank.py`, sizing block
  (`st = o_["lo"]`, then `max(st, en * (1 - max_risk_pct))`). The ledger's R uses it.
- **Card stop** S_c = the stop the card prints. Live rows read `stop` in `results/issued_calls.json`. In the backtest
  it is reconstructed as max(band_low, card_entry × 0.90), with card_entry = the signal-week close if inside the band,
  else the band midpoint (`run_bhanushali_cron.py` `_record_stop`, signal loop). This is the method of
  `2026-12_fill_vs_stop_METHOD.md`.
- **Record stop** S_r = the stop the record's ledger-basis accounting uses, `call_metrics.stop0` = max(S_c, fill × 0.90).
  S_c is the primary comparison, as the owner asked. S_r is reported beside it.
- **Difference**:
  - in % of fill, (S_c − S_e) / fill × 100;
  - in R units of the engine's risk, (S_c − S_e) / (fill − S_e).
  - The sign says which stop is higher.
- **Exit differs.** The engine's stop exit is a weekly close at or below the stop (`wc <= p["stop"]`, exit at the next
  open).
  - For each fill: the weekly closes (ISO weeks, last close of each week) from the entry week up to and including the
    week of the actual exit, or the record's as-of date for an open call.
  - h_e = the first week whose close ≤ S_e; h_c = the same for S_c.
  - **An exit differs when h_e ≠ h_c**: one rule is hit in the window and the other is not, or both are hit in
    different weeks.
  - Also reported: the count where the card stop is hit before the actual exit and the engine stop is not, and the
    reverse.
  - **Initial stops only.** The engine later raises its stop (lock-in at +1.5R, trail after a partial). That is
    labelled as an artifact (§4).

## 2. Populations

- **Live:** all 39 filled calls (FILLED + EXITED) in `results/issued_calls.json` as of its `as_of`. Prices come from
  the live cache `C:/ns-techm/data/ohlcv.pkl` (sha256 recorded). Only derived per-call figures are committed; no raw
  price data.
- **Backtest:** the 655 Grade-A fills of the live-config uncapped ledger, 2017-01-01..2024-06-28, **pre-guard**
  (`no_fill_at_or_below_stop` off). This is the same population as `2026-12_fill_vs_stop.md`. The 4 fills at or below
  the card stop are reported separately, because S_c ≥ fill makes the R-unit figure undefined there.

## 3. Report

- Per population:
  - n;
  - count with S_c > S_e, S_c < S_e and S_c = S_e (within ₹0.01);
  - median and p90 |difference| in % and in R;
  - **exits that differ**, split by direction;
  - the same counts for S_r.
- A per-call table for live, and a CSV of every backtest fill.

## 4. Artifact checks (to be answered)

1. **Initial stops only.** Later stop raises are ignored, so a difference in exits is a statement about the initial
   stop. It is an upper bound on how often the definitions would change an exit.
2. **Weekly close from daily bars.** The ISO-week last close may differ from the engine's week end on a holiday or
   Saturday session.
3. **The card stop is reconstructed in the backtest.** See the fill-vs-stop rounding check.
4. **Open live calls are truncated at the as-of date.** An exit can still diverge later.

## 5. Replica

A fresh `blind-replica`, given this method only, recomputes the live and backtest counts: the direction split, the
medians and the exits that differ. Counts must agree exactly; medians within 5%.
