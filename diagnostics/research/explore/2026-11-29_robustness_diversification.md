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

## Amendment A1 — before any result (anchor only)

The first run stopped at the long_horizon anchor and printed nothing else. It read 14.52% / 0.647 / −46.26% against
the pin's 0.667 / 15.46% / −46.26%.

The pin predates the calendar annualisation (ADR-0014). The same harness's published reproduction is
`diagnostics/research/2026-11_system_inventory.md:85`, which reads **14.52% / 0.647 / −46.26%**. The anchor check now
uses that figure.

The long_horizon NAV starts on **2017-09-14**, after feature warm-up, not on 2017-01-01. Its pairs in part 3 therefore
start in September 2017. No reading rule changes.

---

## Results

All numbers below are **[measured]** from `diagnostics/research/explore/2026-11-29_robustness_diversification.json`
unless they carry another label. Inputs as the run saw them are exported to `…_inputs/` (CSV).

### Anchors and determinism

| check | result |
|---|---|
| swing live book | 1.025 / −40.1% — PASS |
| 0001 | 21.73% / 1.130 — PASS |
| blend at 15%, worst daily drawdown | −22.85% — PASS |
| long_horizon, 2017–2026 | 14.52% / 0.647 / −46.26%, equal to the inventory reproduction (A1) — PASS |
| direct engine call, swing from 2019 (validates the 2017-start call path) | Sharpe 1.025, equal to the replay — PASS |
| long_horizon run ending 2024-06-30 against a slice of the 2026 run | identical — PASS (no look-ahead from the longer run) |
| PYTHONHASHSEED 0 vs 7 | JSON byte-identical, including input-CSV hashes, after sorting set iteration in part 4 (the first pair differed only in reversal CSV last-bit floats; all statistics were already equal) — PASS |

### Part 1 — trade-order reshuffle vs block bootstrap (2019-03-01..2024-06-28)

Max drawdown, %.

| book | closed trades | terminal Π(1+g): original / shuffle min–max | actual NAV terminal | DD original order | reshuffle p50 / p95 | original's percentile in shuffles | bootstrap full length (278 wk) p50 / p95 | bootstrap 156 wk p50 / p95 | book's own weekly / daily DD |
|---|---|---|---|---|---|---|---|---|---|
| swing | 61 | 1.921 / 1.921–1.921 | 2.711 | 32.9 | 21.5 / 32.0 | 96.1 | 33.6 / **50.6** | 23.4 / 45.3 | 36.6 / 40.1 |
| 0001 | 1,854 | 7.142 / 7.142–7.142 | 6.741 | 15.3 | 3.1 / 4.5 | 100.0 | 31.2 / **42.7** | 21.1 / 39.1 | 31.9 / 37.2 |
| blend at 11% | 1,915 | 2.564 / 2.564–2.564 | 3.262 | 13.4 | 2.3 / 3.4 | 100.0 | 16.2 / **26.1** | 13.8 / 23.7 | 16.2 / 17.7 |

- **Terminal wealth is identical across all 10,000 shuffles.** The maximum relative spread is below 1e-15, which is
  floating-point noise. Pure fixed-fractional compounding is a product, and a product does not depend on order.
- **The actual books' terminal wealth differs from the sequential product.** Swing reads 2.71 against 1.92, 0001
  6.74 against 7.14, and the blend 3.26 against 2.56. The reasons:
  - the books hold 5 to 50 positions at once;
  - each trade's g is measured against equity at entry, not compounded one trade after another;
  - trades still open at the cut are excluded;
  - for the blend, the cash leg and the daily exposure changes are left out.
- **The block bootstrap gives the deeper p95 drawdown for every book**, by +18.6pp (swing), +38.2pp (0001) and
  +22.7pp (blend) at full length.
- **Why.**
  - Clustering: the original trade order sits at the 96th to 100th percentile of the shuffled drawdowns. Losses are
    bunched in time, and shuffling spreads them out.
  - Mark-to-market: a closed-trade sequence realises each trade's P&L only at exit. The drawdown that open positions
    take together while still held (the 2020 crash, for example) never appears. That is why even the original-order
    sequence (15.3% for 0001) is far shallower than the book's own weekly drawdown (31.9%).
  - The block bootstrap resamples the NAV's weekly returns, which keeps both effects inside each 8-week block.
  - Granularity, a point the blind replica raised. 0001 and the blend have about 1,850 to 1,900 tiny overlapping
    trades, each worth about 0.1% of equity. Shuffling that many small increments averages the path flat by the law of
    large numbers, so their shuffle p95 of 3 to 5% is close to meaningless as a drawdown estimate. The comparison is
    informative only for the concentrated 61-trade swing book, and even there the bootstrap is 18.6pp deeper.
    **[inferred]**
- **Sizing keeps the block bootstrap**, as required. The reshuffle understates drawdown risk for these books and
  must not be used for sizing.

### Part 2 — IS (2017-01..2019-02) / OOS (2019-03..2024-06) Sharpe

| book | IS Sharpe [95%] | OOS Sharpe [95%] | OOS/IS [95%] | share of draws with IS Sharpe ≤ 0 | informative? |
|---|---|---|---|---|---|
| 0001 | −0.449 [−1.63, 0.73] | 1.860 [0.80, 3.09] | −4.15 [−41.2, 36.8] | 76% | **no** |
| swing, 2017-start run | 0.873 [−0.50, 2.51] | 1.703 [0.83, 2.58] | 1.95 [−16.7, 21.2] | 11% | **no** |
| *reference: live swing book, 2019 start, OOS slice* | — | 1.029 | — | — | — |

- **Neither ratio is informative.**
  - The IS window has only 536 sessions, and each IS interval straddles zero.
  - The ratio's denominator therefore crosses zero inside the interval. The ratio intervals run to ±17 or ±41, against
    the rule's limit of a width below 1.0.
  - An IS/OOS ratio on a two-year IS window cannot tell decay from noise for these books. **[inferred]**
- **The swing OOS slice depends heavily on the start date.** The same engine, started in 2017 instead of 2019, reads
  **1.703** on 2019-03..2024-06 against the live book's **1.029** on the same dates. The 5-seat book's history is
  path-dependent: which positions are held when the window opens decides the seats for months.
  - Part of this is consistent with the stress suite's 20-path band. That band's p5 was 1.031 and its median 1.253,
    with start dates varied only within the first ~20 sessions. **[measured, `2026-11-19_stress_suite.md`]**
  - A two-year head start moves the slice much further.
  - **This is a single-path artifact of a 5-seat book, not an edge**, and the 2017-start run is not the live book.
    **[inferred]**
- **The IS window's PIT membership looks thin.** The membership file records 25 changes in 2017 and 28 in 2018,
  against 100 to 176 in most later years (135 in 2019). That suggests pre-2019 membership is under-recorded, so the IS
  window may carry survivorship bias. This is consistent with program law: trust folds from 2019 on. **[inferred
  from measured counts]**

### Part 3 — correlation and diversification map (weekly)

Swing pairs cover 2019-01-11..2024-06-28 (286 weeks); long_horizon pairs 2017-09-22..2024-06-28 (354); the rest
2017-01-13..2024-06-28 (390). Down weeks are Nifty 500 TRI weekly return < −2% (36 / 45 / 46 weeks).

| pair (a / b) | Pearson [95%] | Spearman [95%] | down-week Pearson [95%] | rises in sell-offs? | p95 DD 156 wk: a / b / 50-50 | measured reduction vs a / vs b | theoretical 50-50 (reduction vs a / b) | verdict |
|---|---|---|---|---|---|---|---|---|
| swing / 0001 | 0.69 [0.57, 0.79] | 0.66 [0.57, 0.73] | 0.72 [0.33, 0.87] (n 36) | no | 45.7 / 39.1 / 40.3 | +5.4 / -1.2 | 39.0 (+6.7 / +0.1) | PARTIAL |
| swing / long_horizon | 0.59 [0.46, 0.69] | 0.58 [0.46, 0.69] | 0.51 [0.09, 0.67] (n 36) | no | 45.3 / 49.5 / 45.1 | +0.2 / +4.4 | 42.4 (+2.9 / +7.1) | REAL |
| swing / mm50_tri | 0.67 [0.50, 0.79] | 0.63 [0.52, 0.72] | 0.65 [-0.08, 0.88] (n 36) | no | 45.3 / 38.0 / 39.9 | +5.4 / -1.9 | 38.0 (+7.3 / -0.0) | NONE |
| swing / mix_60_40 | 0.66 [0.49, 0.79] | 0.63 [0.52, 0.72] | 0.61 [-0.10, 0.87] (n 36) | no | 45.1 / 23.1 / 33.0 | +12.1 / -10.0 | 31.3 (+13.8 / -8.2) | NONE |
| 0001 / long_horizon | 0.82 [0.76, 0.86] | 0.78 [0.71, 0.84] | 0.73 [0.57, 0.85] (n 45) | no | 40.4 / 50.3 / 44.0 | -3.6 / +6.2 | 43.3 (-2.9 / +7.0) | NONE |
| 0001 / mm50_tri | 0.84 [0.77, 0.89] | 0.80 [0.71, 0.87] | 0.80 [0.56, 0.89] (n 46) | no | 39.6 / 38.1 / 38.1 | +1.5 / +0.0 | 37.3 (+2.3 / +0.8) | REAL |
| 0001 / mix_60_40 | 0.84 [0.77, 0.89] | 0.80 [0.70, 0.86] | 0.79 [0.55, 0.89] (n 46) | no | 39.3 / 23.0 / 30.8 | +8.5 / -7.8 | 30.0 (+9.3 / -7.0) | NONE |
| long_horizon / mm50_tri | 0.78 [0.71, 0.82] | 0.73 [0.65, 0.79] | 0.73 [0.55, 0.83] (n 45) | no | 51.0 / 40.4 / 44.1 | +6.9 / -3.8 | 43.1 (+7.9 / -2.7) | NONE |
| long_horizon / mix_60_40 | 0.77 [0.71, 0.82] | 0.72 [0.64, 0.79] | 0.71 [0.50, 0.81] (n 45) | no | 50.9 / 24.3 / 37.2 | +13.6 / -12.9 | 35.7 (+15.2 / -11.4) | NONE |
| mm50_tri / mix_60_40 | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 0.99 [0.98, 1.00] (n 46) | no | 38.6 / 23.4 / 31.4 | +7.3 / -7.9 | 31.0 (+7.6 / -7.6) | NONE |

The secondary down-market definition (MM50 TRI < −2%, 39 to 53 weeks) gives the same pattern: no pair's down-week
correlation rises above its full-sample value with an interval clear of it.

**Which pairs diversify — plainly.**
- **Two pairs pass the REAL rule, both by noise-sized margins.**
  - swing + long_horizon: the 50/50 combination is 0.23pp shallower than swing alone.
  - 0001 + MM50 TRI: 0.01pp shallower than the TRI alone.
  - Under the rule fixed beforehand they are REAL. As a matter of magnitude, they are not meaningful.
- **swing + 0001 is PARTIAL.** The combination is 5.4pp shallower than swing alone but 1.2pp deeper than 0001 alone.
  Pearson is 0.69.
- **Every pair involving the 60/40 mix is NONE.** Its drawdown cut is de-leveraging, not diversification:
  - 60/40 is 60% of the MM50 TRI, with ρ = 0.998;
  - its diversification ratio against the TRI is 1.00;
  - adding any equity book to it deepens the drawdown by 8 to 13pp.
- **The strategy books are all 0.59–0.85 correlated with one another and with the momentum index.**
- **Correlations do not rise in sell-offs.** Down-week Pearson is within about ±0.15 of the full-sample value, and
  usually below it. The only pair above it is swing/0001, at 0.72 against 0.69. Its interval's lower bound is 0.33,
  so this is not a rise under the fixed rule. Down-week intervals are 2 to 4 times wider.
- **The measured 50/50 p95 sits 0.3 to 2.7pp deeper than the volatility-scaling theory in every pair.** The
  combinations diversify slightly less than their weekly correlation implies. The gap is small: drawdowns here behave
  roughly like volatility, with a modest extra co-crash term.
- **Net: within this set, no pair offers material diversification.** The only large drawdown reductions come from
  holding less equity. **[inferred from measured]**

### Part 4 — short-term reversal bound (PIT Nifty 500, 2019-01..2024-06)

About 497 names per formation date.
- Leg-side cost: weekly 0.31% (bottom) / 0.30% (top); monthly 0.32% / 0.28%.
- Mean turnover per leg per rebalance: 0.87 weekly and 0.88 monthly, which is about 45 turns a year weekly and 10.6
  monthly.

| horizon | reading | mean / period | t | 95% CI of mean | annual gross | annual cost | tax | annual net | clears friction? |
|---|---|---|---|---|---|---|---|---|---|
| 1 week | spread, close-to-close | +0.063% | 0.50 | [−0.24, +0.36]% | +3.3% | 55.3% | 0 | −52.0% | **no** |
| 1 week | spread, tradable (next open) | +0.301% | 2.50 | [+0.02, +0.58]% | +15.6% | 55.3% | 0 | −39.6% | **no** |
| 1 week | long-only, close-to-close | −0.054% | −0.65 | [−0.27, +0.12]% | −2.8% | 28.2% | 0 | −31.0% | **no** |
| 1 week | long-only, tradable | −0.027% | −0.34 | [−0.23, +0.14]% | −1.4% | 28.2% | 0 | −29.6% | **no** |
| 1 month | spread, close-to-close | −0.166% | −0.25 | [−1.23, +1.04]% | −2.0% | 12.7% | 0 | −14.6% | **no** |
| 1 month | spread, tradable | −0.103% | −0.16 | [−1.10, +1.03]% | −1.2% | 12.7% | 0 | −13.9% | **no** |
| 1 month | long-only, close-to-close | +0.077% | 0.18 | [−0.65, +0.86]% | +0.9% | 6.8% | 0 | −5.9% | **no** |
| 1 month | long-only, tradable | +0.022% | 0.05 | [−0.63, +0.76]% | +0.3% | 6.8% | 0 | −6.6% | **no** |

- **Correlation with 0001.**
  - Weekly spread vs 0001's book return: +0.21. Vs the 0001 ranker's spread: −0.03.
  - Monthly: +0.40 vs the book; **−0.41 vs the ranker spread**. Monthly reversal is roughly the mirror image of the
    momentum ranker.
- **Verdict: the gross reversal spread does not clear friction in any of the eight cells.** The best cell, the weekly
  tradable spread at +15.6% a year (t 2.5), covers less than a third of its 55% a year cost. And the spread requires
  overnight shorts, which Indian cash equity does not allow. Every long-only reading is gross ≤ 1% a year, against a
  cost of 6.8 to 28%. This is a weak prior against a January reversal pre-registration on daily data at these
  horizons. **[inferred]** The cheapest test that could change that answer is a lower-turnover form: deciles with
  hysteresis, or reversal used only as an entry-timing filter inside an existing book, where it adds no turnover.
- **Why the tradable spread exceeds the close-to-close spread** (added after first look; a diagnostic, no new
  reading). The top decile gaps up +0.48% overnight after formation and the bottom decile +0.24%. Winners continue
  overnight and reverse intraday. Opens that fell back to the close: 58 of 142,056.

### Artifact check (rule 2)

1. **Sequential compounding vs overlapping positions.** Not ruled out: confirmed, and measured. Actual terminal
   wealth differs from the product by −6% to +41%. This is why the reshuffle understates drawdown, and why sizing
   stays on the block bootstrap.
2. **Open trades excluded / realisation at exit.** Confirmed as a cause of the shallow reshuffle drawdowns. The
   original-order sequence alone is 2.7 to 16.6pp shallower than the book's own weekly drawdown.
3. **Single path / one history.** Not ruled out. Every percentile is one 2017–2024 history resampled. Part 2 shows
   that the swing book's slice Sharpe moves by 0.67 with a different start date.
4. **Blend cash and exposure are not trades.** Acknowledged. The blend's reshuffle covers trade P&L only.
5. **Bid-ask bounce in reversal.** Tested with the tradable variant. The close-to-close spread is not inflated:
   tradable is larger, because of the overnight-gap pattern. Neither clears friction.
6. **Survivorship in reversal.** PIT membership on the formation date. Vanished names are filled at their last close,
   not dropped. The reversal window is 2019 onward, where membership is dense.
7. **Swing 2017–2019 is not the live book**, and pre-2019 membership looks under-recorded. Both are flagged in
   part 2. The IS/OOS reading was uninformative anyway.

### Independent re-derivation (rule 3)

A `blind-replica` worked from `…_replica/SPEC.md` and the raw inputs only, with its own seeds. Its code and numbers
are in `…_replica/replica.py` and `replica_results.json`. It did not read this script, the JSON or the export folder.

| number | pipeline | replica | relative gap |
|---|---|---|---|
| swing reshuffle p95 DD | 32.02 | 32.27 | 0.8% |
| swing bootstrap p95, full length / 156 wk | 50.59 / 45.30 | 51.04 / 45.20 | 0.9% / 0.2% |
| 0001 reshuffle p95 | 4.52 | 4.47 | 1.1% |
| 0001 bootstrap p95, full / 156 | 42.68 / 39.10 | 42.83 / 38.71 | 0.4% / 1.0% |
| blend at 11%, reshuffle p95 | 3.43 | 3.43 | 0% |
| blend at 11%, bootstrap p95, full / 156 | 26.10 / 23.70 | 26.34 / 23.68 | 0.9% / 0.1% |
| terminal Π(1+g), all three books | 1.9214 / 7.1423 / 2.5638 | identical | 0 |
| IS / OOS Sharpe, 0001 | −0.449 / 1.860 | −0.449 / 1.860 | 0 |
| IS / OOS Sharpe, swing 2017-start run | 0.873 / 1.703 | 0.873 / 1.703 | 0 |
| OOS/IS ratio 95% interval, 0001 | [−41.2, 36.8] | [−39.7, 39.7] | 3.7% / 7.9% |
| OOS/IS ratio 95% interval, swing | [−16.7, 21.2] | [−16.4, 20.0] | 1.8% / 5.8% |
| 10 Pearson and 10 Spearman correlations, and the down-week Pearson | — | equal to 3 dp in all 30 | 0 |
| swing/0001 50-50 p95 (combo) | 40.26 | 39.60 | 1.7% |
| swing/long_horizon 50-50 p95 (combo) | 45.10 | 45.54 | 1.0% |
| reversal weekly / monthly spread, mean per period | +0.063% / −0.166% | +0.0630% / −0.1657% | 0 |
| reversal annual cost, spread, weekly / monthly | 55.27 / 12.65 | 55.27 / 12.65 | 0 |
| friction verdicts, 4 cells | all fail | all fail | — |
| reversal vs 0001 book correlation, weekly / monthly | 0.209 / 0.397 | 0.209 / 0.397 | 0 |
| reversal vs 0001 ranker spread, weekly / monthly | −0.032 / −0.412 | −0.032 / −0.412 (from a spec addendum sent after the first replica report) | 0 |

**Reconciliation of the gaps above 5%.** Only the outer tails of the OOS/IS ratio intervals differ by more than 5%
(5.8% and 7.9%). The ratio's IS denominator crosses zero inside its own interval, so its tails are made of draws where
the IS Sharpe is near zero, and those tails are Monte Carlo noise. Two correct implementations with different seeds
will disagree there. Both implementations reach the same reading: uninformative, with intervals spanning tens of
units on both sides of zero. No decision rests on these tails.

All three part 3 verdicts that sit near a threshold hold in the replica:
- swing/long_horizon: REAL. Combination 45.54 against a better leg of 45.80.
- 0001/MM50: REAL. Combination 38.57 against 38.66.
- swing/0001: PARTIAL. Combination 39.60 against a threshold of 39.64; the pipeline reads 40.26 against 40.38.

All three are inside 0.3pp of their threshold in both implementations. The verdict labels are therefore fragile,
even though they agree.

### Added after first look (rule 5)

- The overnight-gap diagnostic in part 4. It explains a declared variant and adds no reading. Multiplicity +1 look,
  descriptive only.
