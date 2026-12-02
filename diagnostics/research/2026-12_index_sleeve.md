# Sizing run 2, fund check (RP-08), index-sleeve grid (RP-02), correlations (RP-03), DSR re-score (RP-01) — 2026-12

**Class: MEASUREMENT / EXPLORATION.** No rule change, no trial, no screen row, no sealed read, no live change.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3** (unchanged).

**Goal line.**
- **Sizing run 2** (SYS-04) asks whether a budget that binds before the 20% cap buys after-tax return at equal
  drawdown.
- **RP-08 / RP-02 / RP-03** describe the index-fund fallback core and its diversifiers after tax and drawdown. That
  is the mission's stated fallback.
- **RP-01** asks how much of the research record survives lifetime multiple-testing deflation.

**Files.**
- Method, committed before any result: [`2026-12_index_sleeve_METHOD.md`](2026-12_index_sleeve_METHOD.md) (`079877d`).
- Scripts:
  - `pipelines/diagnostics/explore_index_sleeve_2026_12.py` (`rp08`, `rp02`, `rp03`, `sizing2`, `rp01`);
  - `pipelines/build/fetch_index_tri_long.py`;
  - the engine runs in `pipelines/diagnostics/diag_sizing_cluster_2026_12.py` (3 configs added).
- Outputs: [`2026-12_index_sleeve/`](2026-12_index_sleeve/).

**Merges this session** (owner-authorised after green CI):
- #244: `42eb670`;
- glossary #245: `4effba9`.

## 0. Declared deviations and corrections to the method

These are scope notes, stated in the METHOD before results unless marked otherwise.
- No "Nifty Midcap150 Low Volatility" index exists.
- No index fund tracks Low Volatility 50, Quality LV 30 or Alpha Quality LV 30, so their TD is the all-funds median.
- AUM was not obtained.
- **Cash before 2013-02** is HDFC Liquid regular − 0.3%/yr, not the T-bill proxy, which was unretrievable. The grid
  therefore starts at the **2006-05** month-end (first return month), not 2005-04 [measured, `rp02.json` `window`].
- **Added after first look:** the METHOD said "94 findings". The folder holds **93** `.md` files (92 findings plus
  README); the 94 came from counting `assets/`. RP-01 scored all 123 candidates found (93 + 30 open
  pre-registrations).

## 1. Sizing run 2 — fixed risk budget on the hybrid R unit, at equal p95 (ADDED AFTER FIRST LOOK, owner option 2)

Setup:
- Idle cash earns the Kotak arbitrage NAV in every book, (a) included.
- The higher-p95 book is scaled into arbitrage until the 20-path median 156-week p95 drawdowns match.
- Window 2019-03..2024-06; prices cut at 2024-06-30.

[measured, `sizing2.json`]

| budget | binds on (budget, not the 20% cap) | mean seats | risk/trade | p95, unscaled | scaled book, k | ΔSharpe vs (a) [5–95%] | Δ after-tax CAGR [5–95%] | paths better |
|---|---|---|---|---|---|---|---|---|
| (a) current | 0% | 7.1 | 1.69% | 43.3 | — | — | — | — |
| **1.00%** | 98.6% | **16.5** | 0.85% | 41.6 | (a), k 0.956 | **+0.22 [+0.09, +0.59]** (pre-tax; after tax +0.18) | **+5.0pp [−1.1, +12.3]** | 16/20 |
| 1.25% | 96.2% | 14.1 | 1.04% | 43.6 | 1.25%, k 0.99 | +0.12 [−0.14, +0.44] | +2.1pp [−6.3, +8.9] | 11/20 |
| 1.50% | 89.1% | 11.2 | 1.26% | 42.1 | (a), k 0.968 | +0.13 [−0.07, +0.45] | +3.5pp [−3.1, +12.3] | 14/20 |

- At 1.00% the book holds about twice as many names (145 trades vs 71 on the base path) at half the risk each. Idle
  cash falls from 11.8% to 7.2%, and fills skipped for cash fall from 2,115 to 1,686.
- At equal drawdown, the whole 5–95% band of ΔSharpe is above zero (+0.09 to +0.59).
- **The budget response is not monotone** (1.00 > 1.50 > 1.25), and the CAGR band crosses zero at every level
  [measured].
- This reads as **the seat (dilution) axis**, the 0131 mechanism, which says the dilution axis is seats, rather than
  as risk-based sizing per se [inferred]. Prior to quote: KILL-14, reshuffle sizing (KILL, epoch v1 book) — not
  re-tested under the current harness.

## 2. RP-08 fund check

[measured, `rp08_funds.csv`; TER is AMFI, November 2026; NAVs are AMFI via mfapi; TD and TE are against the
niftyindices TRI]

| AMFI code | fund (direct, growth) | index | inception | BER / total TER | TD p.a. | TE p.a. | TD by year |
|---|---|---|---|---|---|---|---|
| 150902 | Edelweiss Midcap150 Momentum 50 | Mom 50 | 2022-12-02 | 0.39 / 0.74% | −0.66pp | 0.43% | 2023 −2.15, 2024 −0.31, 2025 −0.77 |
| 150738 | Tata Midcap 150 Momentum 50 | Mom 50 | 2022-10-31 | 0.38 / 0.73% | −1.38pp | 0.50% | −2.64, −1.40, −0.74 |
| 152916 | Kotak Midcap 150 Momentum 50 | Mom 50 | 2024-10-11 | 0.24 / 0.61% | −0.58pp | 0.18% | 2025 −0.64 |
| 150428 | DSP Midcap 150 Quality 50 | Quality 50 | 2022-08-04 | 0.26 / 0.43% | −0.25pp | 0.10% | −0.20, −0.36, −0.25 |
| 150313 | UTI Midcap 150 Quality 50 | Quality 50 | 2022-04-13 | 0.45 / 0.65% | −0.36pp | 0.07% | −0.57, −0.39, −0.46 |
| 150487 | Nippon Alpha Low Volatility 30 | ALV 30 | 2022-08-22 | 0.30 / 0.53% | −0.71pp | 0.21% | −0.92, −0.88, −0.70 |
| 153086 | UTI Alpha Low-Volatility 30 | ALV 30 | 2024-12-03 | 0.51 / 0.76% | −0.62pp | 0.10% | 2025 −0.56 |
| 152616 | Edelweiss Alpha Low Volatility 30 | ALV 30 | 2024-05-21 | 0.28 / 0.54% | −0.64pp | 0.19% | 2025 −0.69 |
| 149158 | ICICI Pru Alpha Low-Vol 30 ETF FOF | ALV 30 | 2021-09-21 | 0.09 / 0.11%* | −0.96pp | 4.84%† | −0.45, −2.05, +2.39, −3.60 |
| 119771 | Kotak Arbitrage | arbitrage | 2013-01-07 | 0.33 / 2.28%‡ | n/a | n/a | CAGR 7.05% |
| 120364 | ICICI Pru Arbitrage | arbitrage | 2013-01-08 | 0.34 / 1.61%‡ | n/a | n/a | CAGR 6.99% |

Notes on the table:
- \* The FOF's own TER; the underlying ETF's TER is not included.
- † NAV-timing noise of an ETF FOF.
- ‡ Total TER includes statutory levies on the derivatives legs.
- **AUM: not obtained.**

**TD fed to RP-02** (median per index):
- Momentum 50: −0.66pp;
- Quality 50: −0.30pp;
- ALV 30: −0.67pp;
- the no-fund indices: −0.64pp (the all-funds median) [assumed].

## 3. RP-02 index-sleeve grid — EXPLORATORY (315 distinct cells evaluated)

The January choice of weights will be pre-registered.

**Model.**
- After tax in the fund wrapper: lot-level FIFO, an annual March rebalance, LTCG 12.5% above ₹1.25L, STCG 20%, with
  set-off and carry-forward.
- The arbitrage leg is taxed as equity. Measured fund TD is applied.
- ₹20L from the 2006-04 month-end to 2026-11.
- Risk is the p95 of the worst 36-month drawdown, from a monthly stationary bootstrap (block 12, 10,000 paths) of
  after-tax MTM returns.

**Best after-tax cell at each drawdown cap**, overall and per B [measured, `rp02.json` `best_by_cap`]:

| p95 cap | best cell | after-tax CAGR | p95 | replay 2008-01..09-03 | 2020-01..06 | 2024-09..26-06 |
|---|---|---|---|---|---|---|
| **−25%** | **30% equity, all Momentum 50** (every B table) | **11.00%** | 25.0 | −25.1% | −7.7% | −6.2% |
| **−35%** | **45% equity, 75:25 Momentum 50 : Quality 50** | **12.35%** | 34.3 | −34.6% | −11.8% | −10.1% |
| −35%, other B | 40% equity, all Mom 50 (LV50 / QLV30 / AQLV30); 45%, 75:25 with ALV30 | 12.21–12.23% | 33.2–34.0 | −33.3 to −34.4% | | |
| **−50%** | **70% equity, 75:25 Momentum 50 : Alpha LV 30** | **14.59%** | 50.0 | −50.3% | −17.6% | −17.0% |
| −50%, other B | 60% all Mom 50 (Q50 / QLV30); 70%, 75:25 (LV50, AQLV30) | 14.36–14.51% | 47.2–49.2 | −47.3 to −49.2% | | |

**Return bought per extra point of p95 drawdown** (best cell to best cell, overall) [measured]:

| from → to | Δ after-tax CAGR | Δ p95 | CAGR per drawdown point |
|---|---|---|---|
| −25% → −35% | +1.35pp | +9.3pp | **0.144pp** |
| −35% → −50% | +2.24pp | +15.7pp | **0.143pp** |

Per B the ratio is 0.136–0.156; the trade-off is nearly linear and close to the same for every diversifier.

**Anchor (rule 4):** 60/40 Momentum 50 / arbitrage, 2017-01..2026-06, in this model [measured,
`rp02.json` `anchor_60_40_2017_2026`]:
- **After-tax CAGR 15.48%** with measured TD, 15.72% with the 0.30% TER only. That is within **0.16pp** of the
  committed 15.64% (`2026-11-19_static_long_window_alpha`), so it **matches within 0.3pp**. It is **0.51pp** above
  ST-01's 14.97%. **Correction (owner, 2026-12-02):** ST-01 *is* committed: `forward/drafts/2027-01/decisions.md`
  item 0, and `diagnostics/research/explore/2026-11-20_cash_leg_reconciliation.json`
  (`added_after_first_look_index_drag_sensitivity`, 60/40 = 14.97 / 24.22). That figure carries fund 150738's
  measured 1.05pp a year extra drag on top of the 0.30% TER, against this model's −0.66pp median TD. That explains
  the 0.51pp gap.
- **p95 18.8%** (monthly, 36-month window, block 12) against 23.99% (weekly, 156-week, block 8) for the same mix.
  **The monthly metric reads about 5pp shallower**: monthly sampling hides intra-month troughs (the historical monthly
  max drawdown is −15.8% against −22.1% daily). So the −25 / −35 / −50% caps in this grid are looser than the same
  caps on the weekly scale. **On the weekly scale the "−25%" cell would sit near −30%** [inferred].

**Provider back-test vs live history** (pre-tax TRI CAGR, pre-launch vs post-launch) [measured, `pre_post_launch`]:

| index | launch | CAGR before launch | CAGR after launch |
|---|---|---|---|
| Momentum 50 | 2022-08 | 19.0% | 17.6% |
| Quality 50 | 2019-10 | 15.5% | 13.3% |
| Alpha LV 30 | 2017-07 | 16.9% | 12.7% |
| Quality LV 30 | 2017-07 | 15.0% | 11.2% |
| Alpha Quality LV 30 | 2017-07 | 15.9% | 13.2% |
| Low Volatility 50 | 2012-11 | 12.1% | 14.7% |
| Midcap 150 | 2016-04 | 10.2% | 18.0% |

The factor indices made 1.4 to 3.8pp a year less after launch than in their back-tests. The broad Midcap 150 did the
opposite.

## 4. RP-03 correlations

Full-period and rolling 36-month correlation of monthly TRI returns with Momentum 50 [measured, `rp03.json`, chart
`2026-12_index_sleeve/rp03_roll36.png`]:

| vs Momentum 50 | full | rolling median | rolling min (date) | rolling max |
|---|---|---|---|---|
| Midcap 150 | 0.95 | 0.95 | 0.84 (2015-12) | 0.99 |
| Midcap150 Quality 50 | 0.93 | 0.92 | 0.85 (2023-06) | 0.98 |
| Low Volatility 50 | 0.90 | 0.89 | 0.72 (2025-01) | 0.97 |
| Alpha LV 30 | 0.89 | 0.87 | 0.73 (2023-09) | 0.96 |
| Alpha Quality LV 30 | 0.88 | 0.86 | 0.68 (2023-09) | 0.94 |
| **Quality LV 30** | **0.84** | 0.83 | **0.64 (2023-04)** | 0.93 |

**Daily correlation inside the drawdown windows** [measured]:

| window | Quality 50 | LV 50 | ALV 30 | QLV 30 | AQLV 30 | Midcap 150 |
|---|---|---|---|---|---|---|
| 2008-01..2009-03 | 0.95 | 0.89 | 0.92 | **0.85** | 0.88 | 0.98 |
| 2018 | 0.93 | 0.85 | 0.79 | **0.75** | 0.80 | 0.96 |
| 2020-01..06 | 0.98 | 0.95 | 0.93 | **0.90** | 0.92 | 0.98 |
| 2024-09..2026-06 | 0.92 | 0.81 | 0.84 | **0.75** | 0.83 | 0.97 |
| outside the windows | 0.92 | 0.85 | 0.83 | 0.79 | 0.83 | 0.95 |

In the two sharp crashes (2008, 2020) correlation **rises** above its calm level for every diversifier: QLV30 goes
from 0.79 to 0.85 / 0.90. Diversification is thinnest when it is needed. That is why the grid's best mixes barely
use B.

## 5. RP-01 deflated-Sharpe re-score

[measured, `rp01.json`, `rp01_scored.csv`; extraction `rp01_extraction.csv`]

- **Candidates: 123**, of which **51 are scorable** (a reported annualised Sharpe and a window). The 72 not scorable
  break down as:
  - 24 reported no Sharpe;
  - 25 open pre-registrations have no result yet;
  - 12 have no candidate arm;
  - 11 lack a window or a baseline.
- **Lifetime trial counts:** ledger **141** (`nq.validation.dsr.lifetime_n_trials`); family 80; file count 111
  pre-registrations.
- **The bar:** the expected-maximum Sharpe from N trials, with the cross-candidate variance, is **1.30** annualised at
  N = 141 (1.20 at N = 80).

| N | pass DSR > 0.95, raw | after the 50% decay haircut |
|---|---|---|
| 141 (ledger lifetime) | **0 / 51** | 0 |
| 80 (ledger family) | 0 / 51 | 0 |
| 111 (file count) | 0 / 51 | 0 |

- **t > 3** (SR × √years): **11 of 51**.
- The top DSR at N = 141 is **0148** (Sharpe 1.659, DSR 0.80). That Sharpe is the `mem=None` non-live book; the live
  book reads 1.025. Next come 0149 (1.47, DSR 0.65) and 0150 (1.275, DSR 0.48).
- The live swing configuration (0038, 0094 CRS fill, Sharpe 1.132 over 9.5 years) scores **DSR 0.30**.

## 6. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **back-tested index history** (most of every factor index's history pre-dates its launch) | **not ruled out.** Post-launch CAGRs are 1.4–3.8pp below the back-tests, so RP-02's factor legs are optimistic [measured §3]. |
| 2 | **cash proxy before 2013** (liquid − 0.3%) | not ruled out. It covers 2006-05..2013-01, about 80 of 247 months. |
| 3 | **TD for no-fund indices** (all-funds median, −0.64pp) | bounded. The spread of measured TDs is −0.25 to −1.38pp. |
| 4 | **one grid, the best cell picked** (315 cells) | **not ruled out**: the winners are selection-optimistic. The CAGR-per-drawdown-point slope is the robust read; the exact best cells are not. |
| 5 | **monthly vs weekly risk metric** | **quantified**: monthly p95 reads about 5pp shallower than weekly (anchor 18.8 vs 24.0). |
| 6 | **RP-01 extraction ambiguity** | not ruled out. One Sharpe per file (the headline arm); mixed epochs and books; 0148's base is the non-live `mem=None` run. |
| 7 | **sizing run 2: non-base-path cash share borrowed from the base path** | not ruled out. It affects only the arbitrage-on-cash term, which is small at 7–12% cash. |
| 8 | **single history**: 20 paths are a noise band, not independent samples | not ruled out. The sizing-run-2 budget response is non-monotone, which is the tell. |

## 7. Independent re-derivation (rule 3)

A fresh `blind-replica` sub-agent got the METHOD document and the raw files, not the scripts, and wrote its own code
(`2026-12_index_sleeve/replica/replica.py`). It first reproduced #244's cap_a (Sharpe 1.253, after-tax CAGR 24.1%).
[measured, `replica/replica_results.json`]

| number | original | replica | diff |
|---|---|---|---|
| RP-08 TD / TE, five Momentum 50 and Quality 50 funds | §2 | identical to 3 dp | 0 |
| RP-08 TD feed (Mom 50 / Q50 / ALV30 / no-fund) | −0.656 / −0.302 / −0.671 / −0.636 | same | 0 |
| RP-02 distinct cells | 315 | 315 | 0 |
| RP-02 60/40 anchor, bought 2016-12: after-tax CAGR / p95 | 15.48 / 18.80 | 15.48 / 18.86 | 0 / 0.3% |
| RP-02 frontier after-tax CAGR at −25 / −35 / −50% | 11.00 / 12.35 / 14.59 | 11.00 / 12.45 / 14.85 | 0 / 0.8% / 1.8% |
| RP-03 crash-window correlations (2008-09, 2024-26) | §4 | identical to 3 dp | 0 |
| Sizing run 2 ΔSharpe, pre-tax (1.00 / 1.25 / 1.50%) | +0.216 / +0.117 / +0.134 | +0.217 / +0.115 / +0.135 | ≤ 2% |
| Sizing run 2 Δ after-tax CAGR | +5.0 / +2.1 / +3.5pp | +4.9 / +2.2 / +3.5pp | ≤ 2% |
| RP-01 passes at N = 141 / 80 / 111, raw and haircut; t > 3; the bar | 0 / 0 / 0; 11; 1.301 | same; 11; 1.301 | 0 |

**Reconciled before reporting (rule 3).**
- **Sizing-run-2 Sharpe convention.** The replica's headline ΔSharpe was **after tax**: +0.184 / +0.096 / +0.092.
  This study's figures are **pre-tax**, and on that convention the two agree. The after-tax figures are 0.02–0.04
  lower. Both are reported; neither changes the sign or the non-monotone shape.
- **RP-02 best cell.** Every cell's after-tax CAGR is identical in both runs. The **winning cell differs** at −35%
  (the replica picked 55% equity, 50:50 with AQLV30) and at −50% (65%, all Momentum 50). The reason is that the two
  independent bootstrap draws put those cells on opposite sides of the cap: 35.1 vs 34.6, and 50.2 vs 49.2. So the
  **frontier CAGR is robust** (within 1.8%), and **the identity of the best cell is not** (artifact 4, now measured).
  The January pre-registration should fix weights from the frontier, not from a named winning cell.
- **Replay start.** The 2008 replay counts from the Dec-2007 month-end, so January 2008 is included. The replica
  reports both starts; on this convention it matches (25.07 vs 25.1).
- **Other ambiguities** are listed in `replica/RESULT.md` (34 items):
  - the 365-day lot rule;
  - including the ALV30 FOF;
  - the HDFC Liquid ×100 face-value jump on 2015-08-30, outside RP-02's liquid window.

  None moves a headline.

## 8. Owner decisions

1. **Sizing run 2 → January?**
   - (a) Pre-register "fixed 1.0% budget on hybrid R, 20% cap kept" as a trial. For: +0.22 Sharpe [+0.09, +0.59] at
     equal p95, 16/20 paths, twice the seats. Against: non-monotone in the budget, a CAGR band crossing zero,
     KILL-14 as a prior.
   - (b) Park it. Its gain reads as seat dilution, the 0131 axis.
2. **RP-02 core weights for the January pre-registration.**
   - Evidence: about 0.14pp of after-tax CAGR per extra point of p95 drawdown, at every level and for every
     diversifier.
   - Choose the drawdown budget first. −25% (monthly scale) is 30% Momentum 50 / 70% arbitrage at 11.0% after tax;
     −35% is 45% equity at 12.35%.
   - The quality / low-vol B legs add at most about 0.15pp; their back-tests run hot and they correlate 0.85–0.98
     with Momentum 50 in crashes.
3. **Which drawdown scale binds the mission's −25%?** Monthly 36-month p95 (this grid) or weekly 156-week p95 (prior
   studies): they differ by about 5pp on the same mix.
4. **RP-01 read.** No candidate clears a lifetime-deflated Sharpe bar (1.30 at N = 141). Options:
   - (a) adopt DSR at the lifetime N as the January promotion gate;
   - (b) keep the post-reset N = 3 (the owner's 2026-08-07 decision) and report the lifetime figure beside it.

## 9. Owner decisions taken (2026-12-02)

- The mission's −25% is the **weekly** 156-week p95; monthly figures are labelled and never a pass/fail.
- Sizing run 2 is parked for the swing book. The 1.0% hybrid-R budget is the default sizing for future discretionary
  pre-registrations.
- Core weights come from the frontier (RP-26), never from a named cell.
- The promotion gate is DSR at lifetime N = 141, with N = 3 beside it.

These are recorded in `forward/drafts/2027-01/decisions.md` and CLAUDE.md.
