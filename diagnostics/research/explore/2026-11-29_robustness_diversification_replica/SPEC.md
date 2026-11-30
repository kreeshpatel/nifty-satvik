# Blind-replica spec: robustness and diversification measurements, 2026-11-29

Re-derive the numbers below from **this spec and the raw inputs only**. Do **not** read:
- `pipelines/diagnostics/explore_robustness_diversification.py`;
- `diagnostics/research/explore/2026-11-29_robustness_diversification.json`;
- the `_inputs/` export folder;
- the Results section of the `.md`.

Write your code to `diagnostics/research/explore/2026-11-29_robustness_diversification_replica/replica.py` and your
numbers to `replica_results.json` in the same folder. Use your own seeds. With 10,000 draws, bootstrap percentiles
should land within about 5% relative of any correct implementation.

Holdout: **no return or price after 2024-06-30 may enter any statistic.** Truncate every series at 2024-06-28 (the
last session) before computing anything.

## Raw inputs (data, not code)

- `.cache/robust_sizing/navs.pkl` (pandas pickle, dict):
  - `swing`: daily NAV in rupees, the live swing book, 2019-01-01..2024-06-28;
  - `swing_ledger`: trades, with columns `tkr, entry_date, exit_date, reason, net_pnl, …`;
  - `momentum`: 0001's daily NAV in rupees, 2017-01-02..2026-06-29. Truncate it at 2024-06-28;
  - `momentum_trades`: trades, with columns `ticker, entry_date, exit_date, pnl, …`.
- `.cache/robustness_div/swing_2017-01-01.pkl`: dict, where `nav` is the swing engine's daily NAV started on
  2017-01-01.
- `.cache/robustness_div/lh.pkl`: dict, where `"2024-06-30"` is the long_horizon daily NAV, 2017-01..2024-06.
- `diagnostics/research/benchmarks/tri/nifty_midcap150_momentum_50_tri.csv` and `nifty_500_tri.csv`, with columns
  `date, tri`.
- `.cache/arbitrage_nav/119771.json` (Kotak Arbitrage) and `120364.json` (ICICI Arbitrage), both mfapi format:
  `data` is a list of `{date: "dd-mm-yyyy", nav}`.
- OHLCV: in Python, with `sys.path` including the repo root and `scripts/`:
  - `from run_bhanushali_path1 import corrected_universe`, then `corrected_universe()` returns
    dict ticker → DataFrame with columns `Open, High, Low, Close, Volume` and a date index.
  - Membership: `from nq.data.membership import load_membership`, then `load_membership()` returns dict
    ticker → list of (from_date, to_date). A ticker is a member on day d if any from ≤ d ≤ to.
- `.cache/robustness_div/rank0001.pkl`: DataFrame (date × ticker) of the 0001 ranker score (NMS). NaN means not
  eligible or not ranked.

Shared definitions:
- **Weekly returns.** Take the last value of the daily NAV in each week ending Friday (`resample("W-FRI").last()`),
  then `pct_change`, then drop the first NaN.
- **Max drawdown** of a return path r_1..r_h: build NAV = [1, cumprod(1 + r)], and take
  max(1 − NAV / running max) × 100.
- **Stationary bootstrap**, mean block L. The first index is uniform on [0, T). At each later step, with probability
  1/L jump to a new uniform index; otherwise move to (previous + 1) mod T.

## R1: reshuffle vs bootstrap (window 2019-03-01..2024-06-28)

Three books:
- **swing**: NAV = `swing`.
- **0001**: NAV = `momentum`.
- **blend_vt11**:
  1. Take the daily returns of momentum and of swing, both NAVs windowed to 2019-03-01..2024-06-28 before taking
     `pct_change` (drop the first NaN).
  2. Intersect the dates.
  3. Combined return r = 0.7·r_mom + 0.3·r_sw.
  4. vol = 20-day rolling std of r, shifted by 1 day, × √252.
  5. exposure = min(1, 0.11/vol), with exposure set to 1 where vol is NaN.
  6. blend return = exposure·r + (1 − exposure)·0.06/252.
  7. NAV = cumprod(1 + blend return).

**Trades.**
- swing: ledger rows with `reason != "eos"`.
- 0001: all rows.
- Keep only trades with entry_date ≥ 2019-03-01 and exit_date ≤ 2024-06-28 (dates normalised to midnight).
- g = pnl / (the book's NAV on the last date strictly before entry_date). pnl is `net_pnl` for swing and `pnl` for
  0001.
- Blend trades = the union of both legs' trades, with g scaled: g_blend = w × exposure_(last date ≤ entry_date) ×
  g_leg, where w = 0.7 for 0001 and 0.3 for swing. Use the 11% exposure series above.
- Original order: sort by exit date, then entry date, then ticker.

**For each book:**
- (a) the original-order max drawdown of the sequence g;
- (b) 10,000 random permutations of g: p50 and p95 of max drawdown, plus terminal wealth Π(1+g) for the original and
  its spread across the permutations;
- (c) the stationary bootstrap of the book's weekly returns over the window, L = 8, 10,000 draws:
  - h = the length of the weekly series: p50 and p95 of max drawdown;
  - h = 156: p50 and p95 of max drawdown;
- (d) the actual NAV terminal ratio, last/first over the window.

## R2: IS/OOS Sharpe

- **Books.** 0001 = `momentum`; swing = `swing_2017-01-01.pkl["nav"]`.
- **Daily returns.** Window the NAV to 2017-01-01..2024-06-28, then `pct_change`, then drop the first NaN.
- **Periods.** IS = 2017-01-01..2019-02-28; OOS = 2019-03-01..2024-06-28.
- **Sharpe** = mean / std (ddof 1) × √252.
- **Intervals.**
  - Stationary bootstrap of each period's daily returns separately: L = 40, 10,000 draws, h equal to the period
    length.
  - Report the 2.5th and 97.5th percentiles of each Sharpe.
  - The ratio is OOS/IS, computed draw by draw (draw k of OOS ÷ draw k of IS). Report its percentiles.

## R3: correlations (weekly, 2017-01-01..2024-06-28, pairwise-complete weeks)

**Series:**
- swing: `swing`;
- 0001: `momentum`;
- long_horizon: `lh["2024-06-30"]`;
- mm50_tri: the TRI;
- mix_60_40, built on 0001's NAV dates within the window:
  - index return = daily `pct_change` of the MM50 TRI (forward-filled onto those dates), minus 0.003/252;
  - arb return = the mean of the Kotak and ICICI daily NAV returns, each forward-filled onto those dates (NaN → 0);
  - start with 0.6 in the index and 0.4 in arb;
  - each day, grow each piece by its return; NAV = the sum of the two pieces;
  - after the update on the last session on or before 31 March of each year, reset the pieces to 60/40 of the total.

For all 10 pairs:
- **Full-sample correlations.** Pearson and Spearman. 95% interval from a stationary bootstrap of the pair's rows:
  L = 8, 10,000 draws, h = T.
- **Down weeks.** Weeks in which the Nifty 500 TRI weekly return is below −0.02. Report the Pearson on those weeks
  and the number of such weeks. Inside each bootstrap draw, the down-week correlation uses the draw's own down weeks;
  report its 95% interval.
- **Drawdown, h = 156.**
  - Stationary bootstrap, L = 8, 10,000 draws. Use the **same index draws** for a, b and c = 0.5a + 0.5b.
  - Report the p95 max drawdown of a, b and c.
  - Theoretical p95 of c = (0.5·p95_a + 0.5·p95_b) × σ_c / (0.5σ_a + 0.5σ_b), where σ is the weekly std over the
    pair's weeks and σ_c = √(0.25σ_a² + 0.25σ_b² + 0.5ρσ_aσ_b), with ρ the full-sample Pearson.

## R4: reversal (PIT Nifty 500, formation dates 2019-01-01..2024-06)

- **Prices.** Truncate every series at 2024-06-30. Market calendar = dates on which at least 100 tickers have a Close.
- **Formation dates.**
  - weekly: the last calendar session of each W-FRI week;
  - monthly: the last session of each month.
- **For each formation date t** with previous formation t0 and next t1:
  - Universe: tickers that are members on t, with a non-NaN Close at both t0 and t.
  - prior = Close_t / Close_t0 − 1.
  - Next close = the ticker's last available Close on or before t1 (forward-filled).
  - gross next = next close / Close_t − 1.
  - Deciles: rank prior with ties broken by order, then cut into 10 equal-count groups. The bottom decile has the
    lowest prior.
  - spread_t = mean gross next (bottom) − mean gross next (top).
  - long-only_t = mean gross next (bottom) − mean gross next (whole universe).
  - Turnover per leg: τ = 1 − |D_t ∩ D_previous| / |D_t|. The first period counts as 1.
- **Cost.** Per-name cost per leg-side = 0.0013 + slippage. Slippage comes from the 20-session rolling mean of
  Close × Volume at t (min 10 periods): 0.0005 if ≥ 50e7, 0.0022 if ≥ 5e7, else 0.0040. A leg's period cost =
  2 × τ × the mean of its names' per-name cost.
- **Annualisation** factor P = 52 (weekly) or 12 (monthly).
  - Annual gross = mean(spread) × P.
  - Annual cost = mean over periods of (cost_bot + cost_top) × P.
  - Tax = 0.208 × max(annual gross − annual cost, 0).
  - Clears friction iff annual gross > annual cost + tax.
  - Do the same for long-only, which pays only the bottom leg's cost.
- **Correlation.** Pearson between the gross spread series and 0001's NAV return over (t, t1], using the last NAV on
  or before each date.
- **Report**, for weekly and monthly: number of periods, mean spread per period (%), its t-statistic, annual
  gross / cost / tax, the friction verdict, mean τ per leg, the same for long-only, and the correlation with 0001's
  book return.

Write every number to `replica_results.json`, with keys that mirror R1–R4.
