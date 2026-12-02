# Sizing gap, cluster concentration and active share, 2026-12 — METHOD (committed before any result)

**Class: MEASUREMENT.** No rule change, no trial, no screen row, no sealed read. The cluster caps are **bounds**, not
candidates. **Standing counts: screens 25 · sealed opens 4 · n_trials 3** (session brief; unchanged).

**Goal line.** Roadmap System 4 (Sizing engine) and System 6 (Risk manager), P1 measurement. The roadmap rows are the
sizing-gap measurement (risk-based vs fixed ₹2L, finding 0131's trade-off) and the cluster-concentration measurement.
They measure whether how much is bought, and how much sits in one cluster, moves the swing book's risk-adjusted,
after-tax return and its drawdown. That is the mission's yardstick.

**Holdout guard.** Every backtest reads prices cut at 2024-06-30 (`nq.lab.ensemble.prepare_context` asserts it). The
reporting window is 2019-03-01..2024-06-28, a continuous slice of each run (the stress suite's window). Live data are
2026-07..2026-11.

**IDs from the request not found in the repo** (SYS-04 test plan L3, IDEA-23/24/26, ST-13): every definition below is
taken from the owner's 2026-12-02 request text [assumed]. ST-13 says "stop losses are mostly beta". #242 measured
market as the dominant cause in 16 of 33 live stops (48%) but only 23% of backtest stops, so it is a live-window
reading, not a book property.

Script: `pipelines/diagnostics/diag_sizing_cluster_2026_12.py`. The engine file is not edited. A source-patched copy
carries three hooks, all off by default, and the neutral copy must reproduce the committed `lab_cache` ledgers exactly
before any patched run (`cmd_runs`).

---

## 1. Sizing gap (System 4)

**Books.** CAP is the live capped ₹10L book, `replay({})` config. UNC is the uncapped call record,
`{"uncapped": True}`: every Grade-A fill, sized off a fixed ₹10L.

**(a) current sizing**: the engine's own `shares = min(2% × E / (entry − stop), 20% × E / entry)`.
- E is the sizing equity: NAV for CAP, a fixed ₹10L for UNC.
- The notional cap binds on almost every fill, so (a) is in effect 20% of E: a fixed ₹2L in UNC, and NAV-scaled
  (₹2L at ₹10L) in CAP. This is "the current fixed ₹2L notional" of the request.

**(b) risk-based, hybrid R** (`install_engine` hook 1):
- R_unit = max(entry − stop, ATR13w), where ATR13w is the weekly **true-range** ATR(13) over completed ISO weeks up to
  and including the signal week (`weekly_atr13`). The engine's own `atr_at` is a 10-week high−low range, so it is not
  used.
- shares = B × E / R_unit, then capped at 20% notional (unchanged), at 5% of 20-day rupee ADV / entry, and in CAP at
  **2 positions per PIT cluster** (hook 2). 2 is the middle of step 2's grid, chosen here before results.
- The stop, every target and every R stay on (entry − stop): only the share count changes.
- Sensitivity: **(b) without the cluster cap** (`cap_b_nocl`), to separate sizing from clustering.
- UNC (b) has no cluster cap: the call record trades every signal.

**Risk budget B** (`calibrate_B`). B is the fraction of E for which the mean designed risk per trade,
shares × (entry − stop) / E, is the same under (b)'s formula as under (a)'s. It is evaluated on (a)'s base-run fills,
solved by bisection, separately for CAP and UNC, and reported as a fraction and in ₹ at ₹10L. This is a matching
condition, not a fitted parameter; the achieved mean risk in the (b) run is reported beside it.

**Paths.** `nq.lab.ensemble.draw_perturbations(20, DEFAULT_SEED)`: cost ±10bp per side and a start in the first ~20
sessions, the same draws as prompt 1 and the stress suite. Every config runs on the same 20 draws, so differences are
paired path by path. The **base path** (start 2019-01-01, no cost jitter) supplies the trade-level numbers.

**Metrics.**
- **Sharpe**: mean/std × √252 of daily NAV returns on the window (`sharpe`).
  - UNC: daily ΔP&L / ₹10L. The uncapped book is additive and its NAV is not a capital account.
- **After-tax CAGR** (`after_tax_cagr`):
  - CAP: the repo's `nq.runner.research.after_tax_curve` (calendar-year STCG 20% on net positive realised P&L, paid
    out each year so it stops compounding), CAGR over the window.
  - UNC: mean yearly (P&L − 20% × max(0, that year's realised P&L)) / ₹10L.
  - Known gaps: LTCG, carry-forward and the FY boundary are not modelled.
- **156-week p95 drawdown** (`p95_dd`): stationary block bootstrap of W-FRI weekly returns, mean block 8 weeks,
  10,000 draws (`explore_blend_drawdown_sizing.boot_dd`). The p95 is taken per path; the median over paths is
  reported. Max drawdown is reported beside it.
- **Rupee loss per stopped trade** (base path, `trade_metrics`), for `stop` / `stop_part` exits with entries in the
  window and non-degenerate stops:
  - net_pnl: mean, sd, CV, p5/p25/p50/p75/p95, IQR, worst;
  - for CAP, also as % of the equity before entry.
- **Seat usage**: mean and median daily positions, and the share of days with ≥ 5 positions.
- **Idle cash**: 1 − mean invested fraction.
- Fills skipped for lack of cash, and fills skipped by the cluster cap.
- **F0131 trade-off**, which says tight stops mean big notional, which means fewer seats:
  - Spearman(stop % at entry, notional weight at entry) and Spearman(stop %, risk at entry);
  - the share of fills where the notional cap binds;
  - Friday weeks split into terciles of the held positions' mean stop width, with mean positions and invested
    fraction per tercile (`f0131_terciles`).
- **Intervals**: over the 20 paths, the median and 5th–95th percentiles, and the same for paired differences
  (b − a). Per-year sign: the median over paths of the calendar-year return difference, and the count of positive
  years.

**Live table (IDEA-24/26)** (`live_r_table`). One row per live call record bought from 2026-07-01, closed or open;
open calls are marked at the last bar and labelled.
- **designed R**: the ledger's R.
- **hybrid R**: designed R × (entry − stop) / R_unit, with live ATR13w from the live cache.
- **money R**: rupee P&L / (B × ₹10L), where B is the UNC calibration. Shares are the ₹10L book's own where it held
  the call, else ₹2L / entry.
- **excess R**: (trade return − Midcap150 TRI return over entry−1 .. exit) × entry / (entry − stop). It is NaN past
  the TRI's last date.

## 2. Cluster concentration (System 6)

Cluster = the PIT peer cluster in `data/peer_clusters.parquet`, at the latest month-end strictly before the date
(`Clusters.of`). These are return-correlation clusters, not sectors.

- **Live ₹10L book** (`live_book_weeks`): weekly snapshots `results/archive/*/paper_portfolio_weekly.json`, the last
  folder per date.
  - Weight = shares × mark / book value.
  - Open rupee risk = max(0, shares × (mark − stop)).
- **Call record** (`call_record_weeks`): every bought call open on a Friday, at ₹2L / entry shares on a ₹10L base,
  marked at the Friday close from the live cache; card stop.
- Per week (`heat_summary`):
  - positions per cluster;
  - **cluster heat** = Σ open rupee risk in the cluster / book value;
  - book heat;
  - weeks with ≥ 3 positions in one cluster;
  - the five hottest cluster-weeks.
- **Shared stops** (`shared_stops`): live stopped call records sharing an exit ISO week **and** a cluster, listed.
- **Backtest** (`cluster_backtest`), CAP base path:
  - Friday positions per cluster. A week is flagged if any cluster holds ≥ 3.
  - The book return over the following week, flagged vs the rest: mean difference, with a stationary block bootstrap
    95% CI (block 8 weeks, 5,000 draws).
  - **Drawdown contribution**: the share of all negative weekly log returns taken while the book is below its prior
    peak that fall in flagged weeks, compared with the share of weeks flagged.
  - The per-year difference.
- **Cap bounds** (BOUND ONLY): CAP (a) with a cap of **1, 2 or 3** positions per cluster (hook 2), against CAP (a).
  - Measured: the 20-path paired differences in Sharpe, after-tax CAGR, p95 and max drawdown; the per-year median
    difference and positive-year count; the number of paths where Sharpe rose.
  - A capped fill is skipped for that session; the order stays live for the rest of its window.

## 3. Active share (IDEA-23)

Active share = 0.5 × Σ|w_book − w_index| = 1 − Σ min(w_book, w_index), with cash as a non-index holding (`_as`).

**Source: NSE Indices** (fetched 2026-12-02 from niftyindices.com, saved under
`diagnostics/research/2026-12_sizing_cluster/inputs/`):
- the current constituent list, `IndexConstituent/ind_niftymidcap150momentum50_list.csv` (50 names);
- the 30-Nov-2026 factsheet, `Factsheet/Factsheet_NiftyMidcap150Momentum50.pdf`, with the top-10 weights
  (46.98% in total).

**No free file of all 50 weights is published**, so (`IndexWeights`):
- POINT gives each of the other 40 names an equal share of the remaining 53.02% at 30-Nov;
- the bounds give them 0 (upper bound of active share) or the 10th weight, 2.70% (lower bound);
- every weight is drifted from 30-Nov to the date by the name's price ratio, and POINT is renormalised.
- **ASSUMED: no constituent change between the June-2026 rebalance and 30-Nov-2026.**
- No published list covers earlier windows, so nothing before 2026-06 is computed.

**Books measured:**
- the live ₹10L book, every Friday snapshot;
- **0001's target book**: top 30 mid-band names by its NSE momentum score, 1/30 each, built as
  `update_records.momentum_run` builds it, on the live scan cache, at the month-ends 2026-06-30..2026-11-27.
  - This is not 0001's paper record, which holds 0 positions since 2026-11-13, and not its 2019–2026 backtest, which
    has no published constituents before 2022 and none in hand before 2026-06.
- Reported: the median of POINT and of both bounds, the slope per step, and first-half vs second-half medians.

## 4. Artifact checks to answer (rule 2)

1. **Calibration circularity.** B is matched on (a)'s fills, but (b) fills a different set of trades. The achieved
   risk is reported.
2. **Single history.** The 20 paths are a noise band on one market path, not independent samples.
3. **Uncapped additivity.** UNC Sharpe and drawdown are on rupees per ₹10L, not on a capital account.
4. **Cluster-cap order effect.** A skipped fill can fill later in its window, so the cap can delay a trade rather than
   remove it.
5. **Active-share weights unknown** for 40 of 50 names; hence the bounds.
6. **Survivorship / PIT.** Membership is PIT in the engine, and clusters are PIT.
7. **Open trades at the cut** carry marked R (eos); live open calls are marked and labelled.
8. **The cluster cap and the hybrid R move together in (b)**; `cap_b_nocl` separates them.

## 5. Replica (rule 3)

A fresh `blind-replica` sub-agent gets this document, the exported run outputs (NAV, ledgers and base-path position
logs per config) and the raw data files, but not the script. From those it recomputes the headline numbers:
- B and the achieved risk;
- the 20-path medians of Sharpe, after-tax CAGR and p95 drawdown for (a) and (b) in both books;
- the stopped-trade rupee-loss dispersion;
- seat usage;
- the ≥3-per-cluster week facts;
- the cap-bound paired differences;
- the live R table;
- the active share medians.

Any decision-driving difference above 5% relative is reconciled before reporting.
