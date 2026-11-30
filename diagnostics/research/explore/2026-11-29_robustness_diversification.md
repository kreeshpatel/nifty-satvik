# Robustness and diversification measurements on existing books — 2026-11-29

**Class: MEASUREMENT.** No new strategy, no trial, no screen, no sealed read, no live change. Nothing here can be
adopted as-is: every number describes a book that already exists (swing live book, 0001, the 70/30 blend at 11%,
long_horizon, the Midcap150 Momentum 50 TRI, the 60/40 index/arbitrage mix) or bounds an idea that has no book yet
(short-term reversal). **Standing counts: screens 25 · sealed opens 4 · n_trials 3**, read from
`diagnostics/research/n_trials.json` and `diagnostics/research/label_screen_ledger.md` at the start of the session;
this study does not move them.

**Mission line.** The mission's −25% worst-drawdown bar is checked by a block bootstrap. This study tests whether
that bootstrap is the conservative choice (part 1), whether the books' Sharpe ratios hold between sub-periods (part 2),
which sleeves actually reduce drawdown when combined (part 3), and whether a reversal sleeve could clear Indian
friction before anyone spends a January pre-registration on it (part 4).

**Holdout guard.** Every return series that enters a statistic passes `nq.research.holdout.assert_pre_holdout`
(nothing after 2024-06-30). 0001 and long_horizon are run to 2026-06-30 **only** to reproduce their published anchors.
The research statistics use slices that end on 2024-06-28.

Script: `pipelines/diagnostics/explore_robustness_diversification.py`. Output:
`diagnostics/research/explore/2026-11-29_robustness_diversification.json`.

---

## Method — written and committed before any result

### Inputs

| book | construction | window used |
|---|---|---|
| swing | `nq.lab.runs.replay({})`, the live 5-seat book: PIT Nifty-500 membership, prices cut at 2024-06-30. Cached in `.cache/robust_sizing/navs.pkl`, built by `explore_blend_drawdown_sizing.navs()` | 2019-01-01..2024-06-28 |
| swing, 2017 start (part 2 only) | Same engine, same `engine_kwargs({})`, with `start` overridden to 2017-01-01. `nq.lab` refuses starts before 2019-01-01, so this run calls `R94.backtest` directly with the replay's exact steps. **It is not the live book's history.** The live book exists only from 2019. | 2017-01-01..2024-06-28 |
| 0001 | Run of record (`run_0001_xsec_momentum.BOOK`), same cache | 2017-01-02..2024-06-28 |
| blend at 11% | `core.vol_target_blend(0001, swing, target=0.11)`: 70/30, 20-session vol lookback, cash at 6%. Both legs windowed first to 2019-03-01..2024-06-28 | 2019-03-01..2024-06-28 |
| long_horizon | `build_bands.long_horizon()` construction (frozen cfg, `compose_ranked_panel`, `run_backtest`), start 2017-01-01, run with end 2024-06-30 | 2017-01..2024-06-28 |
| MM50 TRI | `diagnostics/research/benchmarks/tri/nifty_midcap150_momentum_50_tri.csv` | 2017-01..2024-06-28 |
| 60/40 | 60% index fund (MM50 TRI less 0.30% TER a year, as in `explore_after_tax_comparison.price_series`) and 40% arbitrage fund (the daily mean of the Kotak and ICICI Arbitrage direct-growth NAV returns, `explore_after_tax_frontier.real_cash`). Weights set at the first close, reset at the last session on or before each 31 March, left to drift otherwise (the frontier's static rule). Pre-tax, no fund costs. | 2017-01..2024-06-28 |

**Weekly returns** = `core.weekly_returns`: Friday-to-Friday returns of the daily NAV (`resample("W-FRI").last()`).
**Max drawdown** = max over the path of 1 − NAV/running peak, NAV starting at 1, in % (`core._path_stats`).

### Anchors (rule 4) — the script stops on a mismatch

- swing live book: Sharpe 1.025 / MaxDD −40.1%;
- 0001: 21.73% CAGR / 1.130 Sharpe;
- blend at 15%: worst daily drawdown −22.85%;
- long_horizon: pinned `baseline_v1` 0.667 / 15.46% / −46.26%, on the full 2017-01..2026-06 run. The script prints
  it and stops if it does not match.

### Part 1 — trade-order reshuffle against block bootstrap

- **Trades.** Closed trades with entry ≥ 2019-03-01 and exit ≤ 2024-06-28.
  - swing: ledger rows with `reason != "eos"`;
  - 0001: every trade row, trims included.
  - Trades still open at the cut are excluded from the reshuffle.
- **Per-trade equity fraction.** g_i = pnl_i / NAV_(last close before entry_i).
  - swing pnl = `net_pnl`;
  - 0001 pnl = `pnl`.
  - **Blend:** g_i = w_leg × exposure_(entry day) × g_i(leg), with w = 0.70 for 0001 and 0.30 for swing, and exposure
    from `vol_target_blend` at 11%. The blend's cash interest is not a trade and is left out of the sequence.
- **Sequential fixed-fractional equity.** E_k = Π_{j≤k} (1 + g_j). The original order is by exit date, with ties
  broken by entry date and then by ticker. Terminal wealth E_N is a product, so it is the same under any permutation.
  The script checks this numerically (max relative spread across shuffles) and also reports the actual book's
  NAV_end/NAV_start over the same window. The actual book holds trades at the same time, so its terminal wealth
  differs from E_N. The report gives the size of that gap.
- **Shuffles.** 10,000 uniform permutations, seed 20261129. Max drawdown of each shuffled E path: p50, p95, and the
  percentile of the original order's drawdown.
- **Block bootstrap.** Stationary bootstrap of the book's weekly returns over the same window, mean block 8 weeks,
  10,000 draws (`explore_blend_drawdown_sizing.boot_dd`, its seed rule). Two horizons, both fixed now:
  - h = the full length of the weekly series, the like-for-like comparison with the reshuffle;
  - h = 156 weeks, the sizing convention.
  
  Reported: p50 and p95 of max drawdown, and the backtest's own weekly-NAV max drawdown.
- **Reading.** The method with the deeper p95 at full length is named. The reason is checked by comparing the original
  order's reshuffle percentile with its bootstrap position. Sizing keeps the block bootstrap whatever the result.

### Part 2 — in-sample / out-of-sample Sharpe ratio (diagnostic)

- **Periods.** IS = 2017-01-01..2019-02-28 and OOS = 2019-03-01..2024-06-28. Both are continuous slices of one run
  per book:
  - 0001: the run of record;
  - swing: the 2017-start run.
- **Sharpe** = mean/std of daily returns × √252, no risk-free rate (the engine convention).
- **Intervals.** A stationary bootstrap of each period's daily returns, mean block 40 sessions (≈ 8 weeks), 10,000
  draws, separate seeds for IS and OOS. The ratio is **OOS/IS**, computed draw by draw. Each interval is the
  2.5th..97.5th percentile.
- **"Informative"**, fixed now: the ratio's 95% interval excludes both 0 and 1, and is narrower than 1.0 wide. Anything
  else is reported as uninformative.
- **Reference only:** the live swing book's OOS Sharpe, from its 2019 start.

### Part 3 — correlation and diversification map

- **Series.** Weekly returns of swing (the live book), 0001, long_horizon, MM50 TRI and 60/40, 2017-01-06..2024-06-28.
  Each pair uses the weeks both series share. Swing pairs therefore start in January 2019.
- **Correlations.** Pearson and Spearman, with 95% intervals from a stationary bootstrap of the pair's rows: mean block
  8 weeks, 10,000 draws.
- **Down-market weeks.** Weeks in which the Nifty 500 TRI weekly return is below −2% (primary). As a secondary
  reading, both fixed now, weeks in which the MM50 TRI weekly return is below −2%. Each down-week correlation is
  computed on the down weeks inside each bootstrap draw, so its interval reflects how few such weeks there are. The
  number of down weeks is reported.
- **Drawdown reduction.**
  - 50/50 combination = 0.5·a + 0.5·b, rebalanced weekly.
  - Block bootstrap p95 max drawdown at h = 156: mean block 8, 10,000 draws, the **same index draws** for a, b and
    the combination.
  - Measured reduction vs a = p95(a) − p95(combo); positive means shallower.
- **Theoretical reduction at the measured correlation.**
  - σ_c = √(0.25σ_a² + 0.25σ_b² + 0.5ρσ_aσ_b), from weekly standard deviations and Pearson ρ.
  - DR = σ_c / (0.5σ_a + 0.5σ_b).
  - theoretical p95(combo) = (0.5·p95(a) + 0.5·p95(b)) × DR.

  This assumes drawdown scales with volatility. At ρ = 1 it returns the weighted average of the two drawdowns.
- **Verdict per pair, fixed now.**
  - **REAL**: the combination's measured p95 is shallower than the shallower leg alone.
  - **PARTIAL**: the combination is shallower than the 50/50 average of the two legs' p95 by at least 2pp, but not
    shallower than the better leg.
  - **NONE**: anything else.
  - Separately, **CORRELATION RISES IN SELL-OFFS** if the down-week Pearson exceeds the full-sample Pearson and the
    lower bound of its interval is above the full-sample point estimate.

### Part 4 — short-term reversal feasibility bound (no strategy)

- **Universe.** Names that are PIT Nifty-500 members on the formation date (`nq.data.membership.ticker_in_index_on`),
  with a close on the formation date and on the previous formation date. Prices come from `corrected_universe()`, cut
  at 2024-06-30.
- **Period.** Formation dates from 2019-01 to 2024-06, in two variants, both fixed now:
  - **1-week**: the last session of each W-FRI week;
  - **1-month**: the last session of each month.
- **Sort.** Prior-period return = close_t / close_(t−1) − 1. Names are cut into deciles of that return.
- **Next-period return.** Two definitions, both fixed now:
  - **gross (close-to-close)**: close_(t+1) / close_t − 1;
  - **tradable**: close_(t+1) / open_(first session after t) − 1. This removes the bid-ask bounce and the overnight
    gap captured at the formation close.
  
  A name with no close at t+1 gets its last available close before t+1. It is not dropped, so the next period does
  not depend on survival.
- **Spread.** Spread_t = EW mean next return (bottom decile) − EW mean next return (top decile). Reported: mean per
  period, t (non-overlapping periods, treated as independent), annualised mean (×52 or ×12), and a stationary
  block-bootstrap 95% interval on the mean (mean block 8 periods, 10,000 draws).
- **Long-only reading, fixed now.** Indian cash equity cannot be shorted overnight, so the report also gives the
  bottom decile minus the EW universe.
- **Turnover.** τ_leg,t = 1 − |D_t ∩ D_(t−1)| / |D_t|, per leg. The mean is reported, and annual turnover = mean τ ×
  periods per year.
- **Friction (0153's test, standard costs).**
  - Per-name cost per leg-side = 0.13% (brokerage 0.03% + STT 0.10%, `config.py:47-48`) + tier slippage from the
    name's PIT 20-session rupee ADV at formation (`config.py:60-65`: 0.05% ≥ ₹50 cr, 0.22% ≥ ₹5 cr, 0.40% below).
  - Per-period cost of a leg = 2 × τ × mean leg-side cost of that leg's names.
  - Spread cost = long-leg cost + short-leg cost. The long-only reading pays only the long leg.
  - Tax = 20.8% (STCG 20% + 4% cess) × max(annual net-of-cost return, 0).
  - **Clears friction** iff annualised gross return > annual cost + tax.
- **Correlation with 0001.**
  - (a) Pearson between the spread series and 0001's book return over the same periods (weekly or month-end).
  - (b) Pearson with the 0001 ranker's spread: top-minus-bottom NMS decile among 0001-eligible names in its size
    band, ranked at the same formation date. The returns come from the same next-period definition, on the same
    dates.

### Dependence handling (rule 1)

- Weekly and daily returns are serially dependent. Every interval comes from a stationary block bootstrap. The
  reshuffle is i.i.d. by design, and that is the point of the comparison.
- All books share one market history (2017–2024). Each percentile describes that one history resampled, not a
  population.
- The reversal t-statistic treats non-overlapping periods as independent. The bootstrap interval is the check on that.

### Artifacts to rule out (rule 2) — checked in the results section

1. **Sequential compounding vs overlapping positions.** The reshuffle runs trades one after another, while the books
   hold 5 to 50 at once. Terminal wealth and drawdown are then properties of the sequencing model, not of the book.
2. **Open trades at the cut excluded.** The reshuffle sees only closed trades, while the bootstrap's NAV includes the
   marked open positions.
3. **Single path / one history.** Every number is one 5.5-year history resampled.
4. **Overlap and cash.** The blend's cash interest and exposure scaling are not trades.
5. **Bid-ask bounce in reversal.** Close-to-close reversal is inflated by bounce. The tradable variant tests this.
6. **Survivorship.** PIT membership on the formation date, plus the last-close fill for names that vanish.
7. **Swing 2017–2019 is not the live book.** It is a pre-sample extension. Program law trusts only folds from 2019 on.

### Multiplicity record (rule 5)

Fixed before results:
- part 1: 3 books × 2 bootstrap horizons;
- part 2: 2 books × 3 statistics;
- part 3: 10 pairs × 2 down-market definitions;
- part 4: 2 horizons × 2 return definitions × 2 readings (spread, long-only).

Anything added after the first look is listed below under that heading.

---

## Results

*(appended after the run)*
