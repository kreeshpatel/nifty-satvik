# RP-04 addendum — risk, equal-exposure and equal-risk comparisons, D4 split reconciliation — METHOD

**Committed before any recompute.** It amends `2026-12_rp04_after_tax_METHOD.md`, and everything not named here carries
over. **Class: MEASUREMENT.** No trial counter moves, no sealed read; the swing book stays cut at 2024-06-30.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3.**

**Why** (owner review of #250): D3's 19.62% is a 100%-equity book and cannot be read against D1's 40%-equity core.
D4's STCG/LTCG split disagreed with the replica.

## 0. Defect found before recompute (D2–D4 tax engine)

The trade-level engine (`trade_after_tax`) paid an FY's tax at the first NAV date where `fy_of(date + 1 day)` changes.
**When 31 March is not a trading day (2018, 2019 and 2024 were weekends), that FY's tax was never paid.** This
understated tax and overstated after-tax CAGR for D2, D3 and D4. D1 has its own engine, which pays at the March
rebalance, and is unaffected.

**Fix:** pay at the last NAV date of each FY, detected as `fy_of(next NAV date) != fy_of(date)`. D2–D4 are
recomputed, and the corrected waterfalls replace #250's. This is the leading candidate for the D4 STCG/LTCG
disagreement with the replica (0.70 vs 0.95pp). The recompute tests it.

## 1. D1's own risk

- The D1 base-branch after-tax MTM weekly NAV.
- **Weekly 156-week p95**: block 8, 5 seeds (20261202..06), 10,000 draws, median across seeds.
- Windows: 2006–26, 2017–26 and 2019–24 (the last only to size the D4 comparison).
- **2008 replay** (2006–26) and the 2020 / 2024–26 replays.
- **Plain statement: does D1 at 40% equity meet −25% (weekly p95, block 8, the owner's 2026-12-02 rule)?**

## 2. D0 and D0b (100% equity fund books, same lot engine)

- **D0**: 100% Midcap150 Momentum 50 fund (measured TD −0.66pp), no arbitrage leg.
- **D0b**: 100% 50/50 Momentum 50 + Midcap 150 funds.
- Windows: 2017-01..2026-06 and 2019-01..2024-06.
- Same `d1_run` engine (FIFO lots, annual March rebalance between the two funds for D0b, base branch). Full
  waterfall.

## 3. Head-to-head at EQUAL EXPOSURE (100% equity)

- **D3 vs D0 on 2017–26; D4 vs D0 on 2019–24.**
- Reported for each: after-tax CAGR, **after-tax Sharpe** (weekly after-tax MTM returns, mean/std × √52), and the
  weekly p95 (block 8).
- **After-tax gap**, CAGR_book − CAGR_D0 in pp/yr, with a **95% interval from a stationary block bootstrap of the
  paired weekly after-tax returns** (mean block 8, 2,000 draws; the same index for both series).
- D3/D4 weekly after-tax series = the trade engine's after-tax NAV, sampled W-FRI.

## 4. Head-to-head at EQUAL RISK

- D3 and D4 are scaled down with the arbitrage leg to D1's p95 on the same window:
  r = k · r_book_after_tax + (1 − k) · r_arb · (1 − 0.125).
- k comes from bisection on the 5-seed median weekly p95 (block 8).
- Reported: k and the after-tax CAGR, against D1's after-tax CAGR on the same window (2017–26 for D3, 2019–24 for
  D4).

## 5. D4 STCG/LTCG split reconciliation

After the §0 fix, compare the D4 waterfall steps with the replica's (STCG 0.95, LTCG 1.08, after tax 18.35). Name the
residual cause, if any, and fix whichever side is wrong.

## 6. Artifact checks

1. **Equal exposure is not equal risk**: §3 and §4 are both reported.
2. **Scaling with arbitrage** assumes the arbitrage leg's return (12.5% LT tax approximation on that leg).
3. **D0 uses Momentum 50's measured TD** over 2022–26 for the whole window.
4. **One path; windows of 5.5 and 9.5 years.** The intervals in §3 are conditional on that history.

## 7. Replica

A fresh `blind-replica` re-derives from this addendum only:
- D1's p95 and 2008 replay;
- D0 after tax (2017–26);
- the D3 vs D0 gap with its interval;
- the corrected D4 waterfall.

Agreement within 5%, or explained.
