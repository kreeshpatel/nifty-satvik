# Card/record stop vs engine stop in the live swing backtest — METHOD

**Committed before any compute.** **Class: MEASUREMENT**, a record for the January review. It proposes no rule
change. No trial counter moves; there is no screen row. No sealed read: every run uses the lab's cut universe (last
bar ≤ 2024-06-30, asserted). **Standing counts: screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** This serves the January decision "one stop rule everywhere" (review pack, after #256) and ROADMAP P2,
"Fill-band and minimum-stop questions". #256 counted how often the two stop definitions would exit in a different
week. This measures what the card/record rule does to the whole book.

## 1. The two rules (with source)

- **Engine rule (live today).** S_e = max(band_low, fill × 0.90).
  - Source: `scripts/run_bhanushali_weekly_rank.py`, sizing block (`st = o_["lo"]`, then
    `max(st, en * (1 - max_risk_pct))`).
- **Card/record rule.** S_r = max(S_c, fill × 0.90).
  - S_c = max(band_low, card_entry × 0.90), with card_entry = the signal-week close if strictly inside the band, else
    the band midpoint. The engine already computes this as `orders[t]["card_stop"]` (#253).
  - S_r is `call_metrics.stop0`, the stop the record's accounting uses.
  - Implemented as the research lever `stop_rule="card"`. Default `"engine"` is byte-identical: the golden master
    and the replay parity tests must pass unchanged.
- **Everything downstream follows the rule.**
  - Under each rule, the initial stop sets the risk, the size, R, the +R tranche levels and every later stop move
    (lock-in, trail), exactly as the engine does with its own stop.
  - Nothing else changes: the fill rule, the guard `no_fill_at_or_below_stop` (on in both arms, the live config since
    #253 / guard_v1), the costs, the caps and the exits.

## 2. Runs

- **Config.** The live swing config, `nq.lab.runs.engine_kwargs` with the default (guard_v1). Capped ₹10L book,
  Grade A, PIT membership, the demerger events. Context from `nq.lab.ensemble.prepare_context()`.
- **Window 2017-24:** the engine started 2017-01-01, run to the cut.
- **Window 2019-24:** the engine started 2019-01-01 (the live book's start, as RP-04's D4), run to the cut.
- **Anchor (rule 4).** The engine rule with the guard off, 2019-24, must reproduce RP-04's D4 after-tax CAGR
  **18.28%** (`2026-12_rp04_after_tax.md`, corrected engine) within 0.05pp. Otherwise stop.

## 3. Metrics per rule and window

- **trades:** the ledger rows (closed plus open at the cut).
- **mean hybrid R:** mean over ledger trades of R × (entry − stop0) / max(entry − stop0, weekly ATR13 at the signal
  week). R is the ledger's R. ATR13 is `scripts/call_metrics.weekly_atr13_at` on the panel (the #257 definition).
- **after-tax CAGR:** RP-04's trade-level engine, `explore_rp04_after_tax_2026_12.trade_after_tax(nav, trades, 2.0,
  "full", 0.0)`, on the net NAV and the closed trades' net P&L. Branch: same-day / equity / no surcharge, as in the
  addendum.
- **weekly p95 block 8:** `p95_med` of the after-tax series' weekly returns (156-week horizon, 10,000 paths × 5
  seeds, median), as in the RP-04 addendum.
- **20-path ensemble median.** `nq.lab.ensemble.draw_perturbations(20, DEFAULT_SEED)` gives cost jitter and start
  jitter in early 2019. Each path runs both rules (paired). Reported:
  - the median Sharpe and the median CAGR (pre-tax, `slice_metrics` from REPORT_FROM 2019-03-01);
  - the paired delta's p5 / p50 / p95.
  - Reading rule, as every ensemble: robustly better iff p5 > 0, robustly worse iff p95 < 0, else inside path noise.

## 4. Artifact checks (to be answered)

1. **Single path.** The point backtests are one path each. The ensemble gives the path spread.
2. **Card stop reconstruction.** The card stop is rebuilt from the signal-week close. Live cards may differ in
   rounding. #256 checked the engine stop against the ledger; the card stop is the engine's own `card_stop`.
3. **The notional cap binds** on most positions (`notional-cap` memory: about 55%). A tighter stop does not raise the
   size there, so the effect runs mainly through exits and R units, not size.
4. **Open trades at the cut** are in "trades" and in mean hybrid R (marked), but not in the realised-tax P&L.
   Unrealised gain is liquidated as short-term, as in RP-04.
5. **Window choice.** 2017-24 includes the 2018 midcap fall; 2019-24 is the live start. Both are reported, neither
   chosen after the fact.

## 5. Replica (rule 3)

A fresh `blind-replica`, given this method only, recomputes, for both rules on 2019-24:
- trades;
- mean hybrid R;
- after-tax CAGR;
- weekly p95.

It may call the engine with the lever, but not this study's script. Counts must agree exactly; the other figures
within 5% relative.
