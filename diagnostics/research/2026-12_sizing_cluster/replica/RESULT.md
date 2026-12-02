# Blind replica, 2026-12 sizing / cluster / active share

This was built from `diagnostics/research/2026-12_sizing_cluster_METHOD.md` only. The study script, its json/md/csv
outputs and `calibration.json` were not opened. The code is `replica.py` and the numbers are in `replica_results.json`
and `replica_live_r_table.csv`. Window: 2019-03-01..2024-06-28, sliced from each run.

## Ambiguities resolved (each one is a choice the spec does not fix)

1. **Signal week for ATR13w.** The spec says "completed ISO weeks up to and including the signal week". I took the
   signal week to be the last completed W-FRI week strictly before the entry date's week, for both the backtest and
   live. Live `signal_date` is the same day as `bought_date` in 16 of 66 rows.
2. **ATR(13) smoothing.** I used a simple 13-week mean of the weekly true range, not Wilder's smoothing. The first
   week's TR is high−low.
3. **ADV20.** I used the 20 sessions ending the session before entry, from the cut universe (close × volume).
4. **E for CAP.** I used the NAV of the session before entry. Under (a)'s formula E cancels, so it matters only for the
   ADV cap.
5. **Calibration fill set.** I used all base-run ledger fills from 2019-01-01, including `eos`. The variant with only
   window entries is also reported (CAP B unchanged; UNC 4.42% vs 4.39%).
6. **Notional-cap binding.** Engine stops are clamped at exactly 10% width, so the 2% risk cap and the 20% notional cap
   **tie** on those fills. The share is 84.4% (CAP) / 81.7% (UNC) if ties count as not binding, and 100% if they count
   as binding (observed plog weight ≥ 0.199).
7. **Sharpe.** ddof=1. The first return is 2019-03-01 vs the prior session.
8. **After-tax CAGR, CAP.** I wrote this myself; `nq.runner.research.after_tax_curve` was not imported. Tax is 20% ×
   max(0, the year's realised net_pnl), counting exits inside the window and excluding `eos`. It is applied as a
   fraction of pre-tax NAV at the year's last window session, and the 2024 partial year is taxed at the cut. CAGR is
   calendar-annualised (365.25).
9. **After-tax, UNC.** This is the literal "mean yearly" over calendar-year buckets, with partial 2019 and 2024 left
   unannualised. The total-per-year variant is also reported.
10. **UNC drawdown.** The equity is 1 + cumulative P&L / ₹10L. `boot_dd` compounds the weekly ΔP&L/₹10L as returns.
11. **"Non-degenerate stop".** I took this to mean stop width > 0.5% of entry.
12. **Cluster backtest.** Flagged weeks use the last trading day of each W-FRI week. The next-week return is the W-FRI
    NAV pct_change. Drawdown contribution is a magnitude share: Σ|neg log r| in flagged weeks / Σ|neg log r|. Every
    negative week ends below its prior peak, so the underwater condition is trivial measured after the return. The
    variant "underwater at the week's start" is also reported. The CI uses my own stationary bootstrap (seed 7).
13. **Live designed R.** I used `designed_r` (mean −0.78). `r_multiple`, which includes beyond-stop slippage, gives
    mean −1.21. This is a coin-flip between the two columns.
14. **Live hybrid/excess R.** Trade return = close_price/entry − 1. Stop_part partial books are ignored. TRI runs from
    the last TRI date before bought_date to the last TRI date on or before the exit.
15. **Rupee risk per call.** The call-record shares (₹2L/entry) × (entry − card stop).
16. **Shared stops.** exit_reason ∈ {stop, stop_part}. The cluster is taken at the exit date.
17. **Live snapshots.** I used every archive date (20, last folder per date). Fridays only (15) is reported as well.
18. **Active-share price ref.** The live cache ends 2026-11-27, so the 27-Nov close stands in for 30-Nov. UPPER/LOWER
    are not renormalised (LOWER weights sum to 155%).
19. **0001 target book.** Top 30 by `nms` among eligible MID names on the last panel date ≤ each month-end. I used
    `C:/ns-techm/data/ohlcv.pkl` as the live scan cache, because the repo's `data/ohlcv.pkl` ends 2026-06-29.
